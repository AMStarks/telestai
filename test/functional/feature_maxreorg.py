#!/usr/bin/env python3
# Copyright (c) 2027 The Telestai Core developers
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Test the Telestai max-reorganisation-depth policy restored in 3.0.4."""

from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import assert_equal


class MaxReorgTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 2
        self.setup_clean_chain = True
        # Depth 5, one peer is enough, tip always "caught up".
        self.extra_args = [
            ["-maxreorg=5", "-minreorgpeers=1", "-minreorgage=1000000", "-debug=validation"],
            ["-maxreorg=5", "-minreorgpeers=1", "-minreorgage=1000000", "-debug=validation"],
        ]
        self.supports_cli = False

    def skip_test_if_missing_module(self):
        self.skip_if_no_wallet()

    def init_wallet(self, *, node):
        self.nodes[node].createwallet(wallet_name=self.default_wallet_name, load_on_startup=True)

    def mine_blocks(self, node, n, sync_fun=None):
        """Mine with mocktime gaps so regtest AcceptBlock PoW stays valid (Meraki limit)."""
        addr = node.getnewaddress()
        if node.getblockcount() == 0:
            self.generatetoaddress(node, 1, addr, sync_fun=self.no_op)
            n -= 1
        tip_time = node.getblock(node.getbestblockhash())["time"]
        for _ in range(n):
            tip_time += 121
            node.setmocktime(tip_time)
            self.generatetoaddress(node, 1, addr, sync_fun=self.no_op)
        if sync_fun is not None:
            sync_fun()

    def run_test(self):
        self.connect_nodes(0, 1)
        self.log.info("Mine a shared trunk")
        self.mine_blocks(self.nodes[0], 20, sync_fun=self.sync_blocks)

        tip0 = self.nodes[0].getbestblockhash()
        assert_equal(tip0, self.nodes[1].getbestblockhash())
        height = self.nodes[0].getblockcount()

        self.log.info("Disconnect and let node0 advance past maxreorg")
        self.disconnect_nodes(0, 1)
        self.mine_blocks(self.nodes[0], 10, sync_fun=self.no_op)
        assert_equal(self.nodes[0].getblockcount(), height + 10)
        kept_tip = self.nodes[0].getbestblockhash()

        self.log.info("Node1 builds a competing heavier fork from the old tip")
        self.mine_blocks(self.nodes[1], 12, sync_fun=self.no_op)
        assert self.nodes[1].getblockcount() >= height + 12

        fork_tip = self.nodes[1].getbestblockhash()
        self.log.info("Reconnect: node0 should refuse the deep reorg (bad-fork-prior-to-maxreorgdepth)")
        # LCA-based policy rejects the first competing header, so the fork tip never
        # enters getchaintips. Wait on the reject reason itself, then confirm tip hold.
        with self.nodes[0].busy_wait_for_debug_log([b"bad-fork-prior-to-maxreorgdepth"]):
            self.connect_nodes(0, 1)

        assert_equal(self.nodes[0].getblockcount(), height + 10)
        assert_equal(self.nodes[0].getbestblockhash(), kept_tip)
        assert self.nodes[0].getbestblockhash() != fork_tip

        self.log.info("Override with -maxreorg=100: deep reorg is accepted")
        tip_time = max(
            self.nodes[0].getblock(self.nodes[0].getbestblockhash())["time"],
            self.nodes[1].getblock(self.nodes[1].getbestblockhash())["time"],
        )
        self.restart_node(0, extra_args=[
            "-maxreorg=100", "-minreorgpeers=1", "-minreorgage=1000000", f"-mocktime={tip_time}",
        ])
        self.restart_node(1, extra_args=[
            "-maxreorg=100", "-minreorgpeers=1", "-minreorgage=1000000", f"-mocktime={tip_time}",
        ])
        self.connect_nodes(0, 1)
        self.sync_blocks()
        assert_equal(self.nodes[0].getbestblockhash(), self.nodes[1].getbestblockhash())
        assert self.nodes[0].getblockcount() >= height + 12


if __name__ == "__main__":
    MaxReorgTest(__file__).main()
