#!/usr/bin/env python3
# Copyright (c) 2027 The Telestai Core developers
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Policy-only PQ / witness-v2 gates before and after DEPLOYMENT_MLDSA44."""

from test_framework.authproxy import JSONRPCException
from test_framework.segwit_addr import encode_segwit_address
from test_framework.test_framework import BitcoinTestFramework
from test_framework.test_node import ErrorMatch
from test_framework.util import assert_raises_rpc_error


class PQPolicyTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 1
        self.setup_clean_chain = True
        # Never-active MLDSA44 + require standard relay (regtest otherwise accepts nonstd).
        self.extra_args = [[
            "-vbparams=mldsa44:-2:-2",
            "-acceptnonstdtxn=0",
        ]]

    def skip_test_if_missing_module(self):
        self.skip_if_no_wallet()

    def init_wallet(self, *, node):
        # Avoid deterministic importprivkey (broken for Telestai descriptor wallets);
        # a fresh descriptor wallet is enough for this policy test.
        self.nodes[node].createwallet(wallet_name=self.default_wallet_name, load_on_startup=True)

    def mine_blocks(self, node, n, addr=None):
        """Mine n blocks with mocktime jumps so regtest min-diff stays within Meraki powLimit.

        Regtest genesis uses bits 0x207fffff while Meraki powLimitPerAlgo compacts to
        0x2000ffff. Without a >2*nPowTargetSpacing time gap, GetNextWorkRequired can
        walk back to genesis bits and generatetoaddress then fails AcceptBlock (high-hash).
        """
        if addr is None:
            addr = node.getnewaddress()
        hashes = []
        # Mine the first block at "now" so wallet birthday is not after block time.
        if node.getblockcount() == 0:
            hashes.extend(self.generatetoaddress(node, 1, addr, sync_fun=self.no_op))
            n -= 1
        tip_time = node.getblock(node.getbestblockhash())["time"]
        for _ in range(n):
            tip_time += 121
            node.setmocktime(tip_time)
            hashes.extend(self.generatetoaddress(node, 1, addr, sync_fun=self.no_op))
        return hashes

    def run_test(self):
        node = self.nodes[0]
        funding = node.getnewaddress()
        # COINBASE_MATURITY is 100; need >100 confirmations for the first coinbase.
        self.mine_blocks(node, 120, funding)

        self.log.info("Wallet refuses PQ address creation before activation")
        assert_raises_rpc_error(-8, "not yet active", node.getnewaddress, "", "pq")
        assert_raises_rpc_error(-8, "not yet active", node.getrawchangeaddress, "pq")

        program = bytes(32)
        pq_addr = encode_segwit_address("rtls", 2, program)
        assert pq_addr is not None

        self.log.info("Wallet refuses sends to witness-v2 before activation")
        assert_raises_rpc_error(-6, "not yet active", node.sendtoaddress, pq_addr, 1)

        self.log.info("Wallet refuses PQ change_type / changeAddress before activation")
        dest = node.getnewaddress()
        assert_raises_rpc_error(
            -8, "not yet active",
            node.send, [{dest: 1}], None, "unset", None, {"change_type": "pq", "add_to_wallet": False},
        )
        # fundrawtransaction change_type=pq (input provided; change required)
        utxo = node.listunspent()[0]
        raw_funded_in = node.createrawtransaction(
            [{"txid": utxo["txid"], "vout": utxo["vout"]}],
            [{dest: 1}],
        )
        assert_raises_rpc_error(
            -8, "not yet active",
            node.fundrawtransaction, raw_funded_in, {"change_type": "pq", "add_inputs": False},
        )
        # Explicit PQ change address
        assert_raises_rpc_error(
            -8, "not yet active",
            node.fundrawtransaction, raw_funded_in, {"changeAddress": pq_addr, "add_inputs": False},
        )
        # -changetype=pq must refuse wallet init before activation
        tip_time = node.getblock(node.getbestblockhash())["time"]
        self.stop_node(0)
        self.nodes[0].assert_start_raises_init_error(
            extra_args=[
                "-vbparams=mldsa44:-2:-2",
                "-acceptnonstdtxn=0",
                f"-mocktime={tip_time}",
                "-changetype=pq",
            ],
            expected_msg="not yet active",
            match=ErrorMatch.PARTIAL_REGEX,
        )
        self.start_node(0, extra_args=[
            "-vbparams=mldsa44:-2:-2",
            "-acceptnonstdtxn=0",
            f"-mocktime={tip_time}",
        ])
        # Default wallet should load again after a clean start without -changetype=pq.
        if self.default_wallet_name not in node.listwallets():
            node.loadwallet(self.default_wallet_name)

        self.log.info("New wallets do not install PQ descriptors while mldsa44 is never-active")
        descs = [d["desc"] for d in node.listdescriptors()["descriptors"]]
        assert not any(d.startswith("mldsa44(") for d in descs), descs

        self.log.info("Mempool rejects witness-v2 output creation before activation")
        # Build manually: fundrawtransaction/sendtoaddress refuse PQ destinations by design.
        raw = node.createrawtransaction(
            [{"txid": utxo["txid"], "vout": utxo["vout"]}],
            [{pq_addr: 1}, {funding: float(utxo["amount"]) - 1.0001}],
        )
        signed = node.signrawtransactionwithwallet(raw)
        assert signed["complete"], signed
        result = node.testmempoolaccept([signed["hex"]])[0]
        assert result["allowed"] is False, result
        reason = result.get("reject-reason", "")
        assert "pq-hybrid-not-active" in reason or "scriptpubkey" in reason, result

        self.log.info("With MLDSA44 always active, PQ address creation and v2 outputs are allowed")
        tip_time = node.getblock(node.getbestblockhash())["time"]
        # Keep mocktime so restarted node accepts the already-mined "future" tip.
        self.restart_node(0, extra_args=[
            "-acceptnonstdtxn=0",
            "-vbparams=mldsa44:-1:-1",
            f"-mocktime={tip_time}",
        ])
        # Wallet was created under never-active params; recreate so PQ SPKMs are set up
        # when this build has liboqs.
        for w in node.listwallets():
            node.unloadwallet(w)
        node.createwallet(wallet_name="pq_active")
        descs_active = [d["desc"] for d in node.listdescriptors()["descriptors"]]
        try:
            pq = node.getnewaddress("", "pq")
        except JSONRPCException as e:
            # Builds without liboqs never install PQ scriptPubKeyMans.
            assert e.error["code"] == -12, e.error
            assert not any(d.startswith("mldsa44(") for d in descs_active), descs_active
            self.log.info("Build without liboqs: no PQ addresses even when mldsa44 is active (expected)")
            return

        assert pq.startswith("rtls1"), pq
        change = node.getrawchangeaddress("pq")
        assert change.startswith("rtls1"), change
        assert any(d.startswith("mldsa44(") for d in descs_active), descs_active

        # Fresh wallet needs its own mature coinbases.
        self.mine_blocks(node, 120, node.getnewaddress())
        utxo2 = node.listunspent()[0]
        change_addr = node.getnewaddress()
        raw2 = node.createrawtransaction(
            [{"txid": utxo2["txid"], "vout": utxo2["vout"]}],
            [{pq: 1}, {change_addr: float(utxo2["amount"]) - 1.0001}],
        )
        signed2 = node.signrawtransactionwithwallet(raw2)
        assert signed2["complete"], signed2
        result2 = node.testmempoolaccept([signed2["hex"]])[0]
        assert result2["allowed"] is True, result2


if __name__ == "__main__":
    PQPolicyTest(__file__).main()
