# Telestai Core 3.0.4

**Policy-only security release.** No consensus change. No fork. No reindex.

This is **3.0.3** plus two node-local / wallet-policy fixes that close live
footguns on mainnet. The user agent is `/Telestai:3.0.4/`.

## Who must upgrade first

1. **Mining pools** (especially Rplant) — so they stop mining anyone-can-spend
   witness-v2 outputs and gain the reorg-depth guard.
2. **Exchanges / custodians** — so deposit wallets refuse PQ addresses and deep
   reorgs are harder to force through their nodes.
3. **Explorers and ElectrumX** — so indexers and servers match pool/wallet policy.
4. Everyone else.

In-place upgrade from **3.0.3** (or 3.0.2 with the asset-rule restoration) is
supported. **No reindex is required.**

## Critical: witness v2 / ML-DSA-44 ("PQ hybrid") relay footgun

On mainnet, `DEPLOYMENT_MLDSA44` is still `NEVER_ACTIVE`. At **consensus**,
witness-v2 outputs are anyone-can-spend. In **3.0.3**, mempool policy still
enabled `SCRIPT_VERIFY_PQ_HYBRID` and treated v2 outputs as standard, so nodes
would relay and mine transactions that create or spend those outputs — and any
miner could take the coins.

### 3.0.4 policy (activation-aware)

Until `DEPLOYMENT_MLDSA44` is active for the *next* block (`DeploymentActiveAfter(tip)`):

- Creating witness-v2 outputs is **non-standard** (`pq-hybrid-not-active`).
- Spending witness-v2 is **non-standard** via discourage-upgradable-witness
  (mempool omits `SCRIPT_VERIFY_PQ_HYBRID` until activation).
- Wallet RPCs refuse `getnewaddress` / `getrawchangeaddress` with type `pq`.
- Wallet send / fund paths refuse PQ destinations **and PQ change**
  (`change_type=pq`, PQ `changeAddress`, `-changetype=pq`) with a clear error.
- New descriptor wallets do **not** install PQ scriptPubKeyMans on
  NEVER_ACTIVE networks (or builds without liboqs).
- GUI already hid PQ receive options behind activation (`pqEnabled()`).

When the deployment activates, these gates turn themselves off and PQ hybrid
verification is enabled for mempool acceptance. **Consensus behaviour is
unchanged.**

## High: restore max-reorganisation depth

2.1.8 enforced `nMaxReorganizationDepth` (default **60**),
`nMinReorganizationPeers` (default **4**), `nMinReorganizationAge` (default
**12h**), and `-maxreorg` / `-minreorgpeers` / `-minreorgage`. Those parameters
still existed in 3.0.3 chainparams but were unused.

3.0.4 restores the 2.1.8 semantics in header acceptance (depth measured from the
fork/LCA, skipped during IBD) and keeps the depth cap when serving stale blocks
(honouring `-maxreorg`). Rejection uses a soft `BLOCK_REORG_POLICY` result so
peers are **not** immediately discouraged (2.1.8 DoS(10)-style), unlike treating
the header as consensus-invalid.

### Trade-off (read this)

This is a **node-local** rule, not consensus. If a legitimate reorg deeper than
the cap appears while a node has enough peers and a recent tip, that node will
refuse to follow it. Mixed 3.0.3 / 3.0.4 fleets can therefore **split** on a
deep honest reorg. The benefit on today's low-hashrate Meraki network is
protection against cheap majority-hashrate history rewrites. Operators who need
to follow an exceptional deep reorg can raise `-maxreorg` (or lower peer/age
thresholds) deliberately.

## Unchanged

- No soft fork / hard fork / activation height change
- Meraki PoW, asset rules, protocol **70031**, min peer **70028**
- Treasury / fee address behaviour
- assumevalid / minimum chain work / fixed seeds (not updated in this release;
  current tip values were not verified from a reliable signed source here)

## Upgrade

Replace the 3.0.3 binary with 3.0.4 and restart. Keep the same datadir.
No `-reindex` / `-reindex-chainstate` needed for this release.
