# Juice net Explorer

Fork of [hirosystems/explorer](https://github.com/hirosystems/explorer) at v1.261.0 (the OG
layout, before the redesign; MIT). Branch `juice` is the default.

- Default network: Juice net, read from `NEXT_PUBLIC_MAINNET_API_SERVER`
  (default `https://juicenet.juiceofbtc.com`). On that host nginx sends `/extended/*` to
  `adapter/juice-explorer-api.py` and `/v2/*` to the Juice net node's public RPC gateway.
- The adapter is a read-only Python service (stdlib only) that answers the Hiro-style endpoints
  the explorer calls from the sequencer's own index (`juice-index.sqlite`), plus the node RPC
  for balances and contract source. No sequencer change, full history. Each L2 block is shown
  as its own "burn block". Not available from the index: events, tx results, function args
  (amount/recipient are shown), FT/NFT balances, mempool. Coinbase txs are hidden from the
  recent-transactions list (they still show in blocks).
- Juice box deploy: `/opt/juice-explorer-api/juice-explorer-api.py`, systemd unit
  `juice-explorer-api` (127.0.0.1:3710, CPUQuota 200%, MemoryMax 1G), nginx
  `location /extended/` in `sites-enabled/zz-juicenet`.
- Anchors are Stacks L1 blocks; links go to explorer.stxer.xyz.
- Build: `npx -y pnpm@9 install && npx -y pnpm@9 build`.
