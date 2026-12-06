# Juice net Explorer

Fork of [hirosystems/explorer](https://github.com/hirosystems/explorer) at v1.261.0 (the OG
layout, before the redesign; MIT). Branch `juice` is the default.

- Default network: Juice net, read from `NEXT_PUBLIC_MAINNET_API_SERVER`
  (default `https://juicenet-api.juiceofbtc.com`), an instance of
  [Rapha-btc/juice-stacks-api](https://github.com/Rapha-btc/juice-stacks-api) (branch `juice-subnet`,
  Hiro's API with subnet support restored).
- `/v2/*` calls go to that API, which proxies them to the Juice net node (`STACKS_CORE_RPC_*`).
- Anchors are Stacks L1 blocks; links go to explorer.stxer.xyz.
- Build: `npx -y pnpm@9 install && npx -y pnpm@9 build`.
