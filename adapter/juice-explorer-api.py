#!/usr/bin/env python3
"""Read-only Hiro-style API for the Juice net explorer.

Serves the /extended/* endpoints the explorer (hirosystems/explorer v1.261.0
fork) calls, straight from the sequencer's own index (juice-index.sqlite,
opened read-only) plus the local L2 node RPC for balances and contract source.
No writes, no extra database, no change to the sequencer.

Each L2 block is presented as its own "burn block" holding one block, because
the explorer's block views are built around burn blocks.

Env:
  JUICE_INDEX_DB   path to juice-index.sqlite (default /srv/juice-net/data/juice-index.sqlite)
  JUICE_NODE_RPC   L2 node RPC (default http://127.0.0.1:30443)
  LISTEN_ADDR      default 127.0.0.1
  LISTEN_PORT      default 3710
  HIDE_COINBASE    "1" (default) hides coinbase txs from the global recent-txs list
"""
import json
import os
import re
import sqlite3
import threading
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

DB = os.environ.get("JUICE_INDEX_DB", "/srv/juice-net/data/juice-index.sqlite")
NODE = os.environ.get("JUICE_NODE_RPC", "http://127.0.0.1:30443").rstrip("/")
ADDR = os.environ.get("LISTEN_ADDR", "127.0.0.1")
PORT = int(os.environ.get("LISTEN_PORT", "3710"))
HIDE_COINBASE = os.environ.get("HIDE_COINBASE", "1") == "1"
MAX_LIMIT = 200

_local = threading.local()


def db():
    c = getattr(_local, "conn", None)
    if c is None:
        c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, check_same_thread=False, timeout=5)
        c.row_factory = sqlite3.Row
        _local.conn = c
    return c


def q(sql, args=()):
    return db().execute(sql, args).fetchall()


def q1(sql, args=()):
    return db().execute(sql, args).fetchone()


def node_get(path):
    try:
        with urllib.request.urlopen(NODE + path, timeout=5) as r:
            return json.loads(r.read())
    except Exception:
        return None


def hx(s):
    """Normalise a hash to 0x-prefixed lowercase hex."""
    if s is None:
        return None
    s = s.lower()
    return s if s.startswith("0x") else "0x" + s


def bare(s):
    s = s.lower()
    return s[2:] if s.startswith("0x") else s


def iso(t):
    if t is None or t < 0:
        return ""
    return datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def page(qs, default=30):
    try:
        limit = max(1, min(MAX_LIMIT, int(qs.get("limit", [default])[0])))
    except ValueError:
        limit = default
    try:
        offset = max(0, int(qs.get("offset", [0])[0]))
    except ValueError:
        offset = 0
    return limit, offset


# --- blocks -----------------------------------------------------------------

def block_row(ident):
    """Block row by height (digits) or by block id / hash."""
    if re.fullmatch(r"\d+", ident):
        return q1("SELECT * FROM blocks WHERE height = ?", (int(ident),))
    return q1("SELECT * FROM blocks WHERE block_id = ?", (bare(ident),))


_counts = {"at": 0.0, "map": {}}
_counts_lock = threading.Lock()


def tx_count(block_id):
    """Txs per block. The index has no block_id index, so count them all in one
    grouped scan (~26k rows, a few ms) and cache it for a few seconds."""
    import time
    with _counts_lock:
        if time.monotonic() - _counts["at"] > 5:
            _counts["map"] = {r["block_id"]: r["n"] for r in q("SELECT block_id, COUNT(*) n FROM txs GROUP BY block_id")}
            _counts["at"] = time.monotonic()
        return _counts["map"].get(bare(block_id), 0)


def block_time(b):
    return b["time"] if b["time"] is not None else -1


def burn_block(b):
    t = block_time(b)
    return {
        "burn_block_time": t,
        "burn_block_time_iso": iso(t),
        "burn_block_hash": hx(b["block_id"]),
        "burn_block_height": b["height"],
        "stacks_blocks": [hx(b["block_id"])],
        "avg_block_time": 60,
        "total_tx_count": tx_count(b["block_id"]),
    }


def block_v2(b):
    t = block_time(b)
    h = hx(b["block_id"])
    return {
        "canonical": True,
        "height": b["height"],
        "hash": h,
        "block_time": t,
        "block_time_iso": iso(t),
        "tenure_height": b["height"],
        "index_block_hash": h,
        "parent_block_hash": hx(b["parent"]),
        "parent_index_block_hash": hx(b["parent"]),
        "burn_block_time": t,
        "burn_block_time_iso": iso(t),
        "burn_block_hash": h,
        "burn_block_height": b["height"],
        "miner_txid": "0x",
        "tx_count": tx_count(b["block_id"]),
        "execution_cost_read_count": 0,
        "execution_cost_read_length": 0,
        "execution_cost_runtime": 0,
        "execution_cost_write_count": 0,
        "execution_cost_write_length": 0,
    }


def block_v1(b):
    v = block_v2(b)
    txs = [r["txid"] for r in q("SELECT txid FROM txs WHERE block_id = ? ORDER BY tx_index", (bare(b["block_id"]),))]
    v.update({
        "txs": txs,
        "microblocks_accepted": [],
        "microblocks_streamed": [],
        "microblock_tx_count": {},
        "parent_microblock_hash": "0x",
        "parent_microblock_sequence": 0,
    })
    return v


# --- transactions -----------------------------------------------------------

CALL_TYPES = {"contract-call", "withdraw", "ft-transfer"}


def tx_obj(body):
    b = json.loads(body) if isinstance(body, str) else body
    t = b.get("time")
    if t is None:
        row = q1("SELECT time FROM blocks WHERE height = ?", (b["height"],))
        t = row["time"] if row and row["time"] is not None else -1
    status = b.get("status") or "success"
    # back-filled rows have no receipt; they were mined in a block, so show them
    # as anchored rather than "pending"
    if status == "unknown":
        status = "success"
    parent = q1("SELECT parent FROM blocks WHERE height = ?", (b["height"],))
    kind = b.get("type")
    tx = {
        "tx_id": b["txid"],
        "nonce": b.get("nonce", 0),
        "fee_rate": str(b.get("fee", "0")),
        "sender_address": b.get("sender", ""),
        "sponsored": False,
        "post_condition_mode": "allow",
        "post_conditions": [],
        "anchor_mode": "any",
        "block_hash": hx(b["block_id"]),
        "block_height": b["height"],
        "block_time": t,
        "block_time_iso": iso(t),
        "burn_block_time": t,
        "burn_block_time_iso": iso(t),
        "burn_block_height": b["height"],
        "parent_burn_block_time": t,
        "parent_burn_block_time_iso": iso(t),
        "parent_block_hash": hx(parent["parent"]) if parent else "0x",
        "tx_index": b.get("tx_index", 0),
        "tx_status": status,
        "tx_result": {"hex": "0x", "repr": "(ok true)" if status == "success" else ""},
        "event_count": 0,
        "events": [],
        "canonical": True,
        "microblock_canonical": True,
        "microblock_hash": "0x",
        "microblock_sequence": 2147483647,
        "is_unanchored": False,
        "execution_cost_read_count": 0,
        "execution_cost_read_length": 0,
        "execution_cost_runtime": 0,
        "execution_cost_write_count": 0,
        "execution_cost_write_length": 0,
    }
    if kind in ("transfer", "deposit"):
        tx["tx_type"] = "token_transfer"
        tx["token_transfer"] = {
            "recipient_address": b.get("recipient", ""),
            "amount": str(b.get("amount", "0")),
            "memo": b.get("memo", "0x"),
        }
    elif kind == "coinbase":
        tx["tx_type"] = "coinbase"
        tx["coinbase_payload"] = {"data": "0x", "alt_recipient": None, "vrf_proof": None}
    elif kind == "smart-contract":
        tx["tx_type"] = "smart_contract"
        tx["smart_contract"] = {"clarity_version": None, "contract_id": b.get("contract", ""), "source_code": ""}
    else:
        tx["tx_type"] = "contract_call"
        args = []
        if b.get("amount") is not None:
            args.append({"name": "amount", "type": "uint", "repr": f"u{b['amount']}", "hex": ""})
        if b.get("recipient"):
            args.append({"name": "recipient", "type": "principal", "repr": f"'{b['recipient']}", "hex": ""})
        tx["contract_call"] = {
            "contract_id": b.get("contract", ""),
            "function_name": b.get("function", kind or ""),
            "function_signature": "",
            "function_args": args,
        }
    return tx


def tx_by_id(txid):
    t = txid.lower()
    if not t.startswith("0x"):
        t = "0x" + t
    row = q1("SELECT body FROM txs WHERE txid = ? ORDER BY height DESC LIMIT 1", (t,))
    return tx_obj(row["body"]) if row else None


def list_result(limit, offset, total, results):
    return {"limit": limit, "offset": offset, "total": total, "results": results}


# --- accounts ---------------------------------------------------------------

def account(principal):
    a = node_get(f"/v2/accounts/{principal}?proof=0")
    if not a:
        return {"balance": "0", "locked": "0", "nonce": 0}
    return {
        "balance": str(int(a.get("balance", "0x0"), 16)),
        "locked": str(int(a.get("locked", "0x0"), 16)),
        "nonce": a.get("nonce", 0),
    }


def stx_balance(principal):
    a = account(principal)
    return {
        "balance": a["balance"],
        "locked": a["locked"],
        "total_sent": "0",
        "total_received": "0",
        "total_fees_sent": "0",
        "total_miner_rewards_received": "0",
        "lock_tx_id": "",
        "lock_height": 0,
        "burnchain_lock_height": 0,
        "burnchain_unlock_height": 0,
    }


def addr_tx_entry(tx, address):
    sent = received = 0
    if tx["sender_address"] == address:
        sent += int(tx["fee_rate"])
    tt = tx.get("token_transfer")
    if tt:
        if tx["sender_address"] == address and tt["recipient_address"] != address:
            sent += int(tt["amount"])
        if tt["recipient_address"] == address:
            received += int(tt["amount"])
    zero = {"transfer": 0, "mint": 0, "burn": 0}
    return {
        "tx": tx,
        "stx_sent": str(sent),
        "stx_received": str(received),
        "events": {"stx": dict(zero), "ft": dict(zero), "nft": dict(zero)},
    }


# --- contracts --------------------------------------------------------------

def contract(contract_id):
    if "." not in contract_id:
        return None
    addr, name = contract_id.split(".", 1)
    src = node_get(f"/v2/contracts/source/{addr}/{name}?proof=0")
    if not src:
        return None
    abi = node_get(f"/v2/contracts/interface/{addr}/{name}") or {}
    row = q1(
        "SELECT txid, height FROM txs WHERE json_extract(body, '$.type') = 'smart-contract' "
        "AND json_extract(body, '$.contract') = ? ORDER BY height LIMIT 1",
        (contract_id,),
    )
    return {
        "tx_id": row["txid"] if row else "",
        "canonical": True,
        "contract_id": contract_id,
        "block_height": row["height"] if row else 0,
        "clarity_version": None,
        "source_code": src.get("source", ""),
        "abi": json.dumps(abi),
    }


# --- search -----------------------------------------------------------------

PRINCIPAL = re.compile(r"^S[PMTN][0-9A-Z]{28,41}$")
CONTRACT = re.compile(r"^S[PMTN][0-9A-Z]{28,41}\.[a-zA-Z][a-zA-Z0-9_-]*$")


def search(term):
    term = term.strip()
    if re.fullmatch(r"(0x)?[0-9a-fA-F]{64}", term):
        tx = tx_by_id(term)
        if tx:
            return 200, {"found": True, "result": {
                "entity_id": tx["tx_id"], "entity_type": "tx_id",
                "tx_data": {k: tx[k] for k in ("canonical", "block_hash", "burn_block_time", "block_height", "tx_type", "tx_id")},
                "metadata": tx,
            }}
        b = block_row(term)
        if b:
            v = block_v1(b)
            return 200, {"found": True, "result": {
                "entity_id": v["hash"], "entity_type": "block_hash",
                "block_data": {k: v[k] for k in ("canonical", "hash", "parent_block_hash", "burn_block_time", "height")},
                "metadata": v,
            }}
        return 404, {"found": False, "result": {"entity_type": "tx_id"}, "error": "not found"}
    if CONTRACT.match(term):
        c = contract(term)
        if c:
            return 200, {"found": True, "result": {"entity_id": term, "entity_type": "contract_address", "metadata": c}}
        return 404, {"found": False, "result": {"entity_type": "contract_address"}, "error": "not found"}
    if PRINCIPAL.match(term):
        return 200, {"found": True, "result": {"entity_id": term, "entity_type": "standard_address"}}
    return 404, {"found": False, "result": {"entity_type": "invalid_term"}, "error": "not found"}


# --- routing ----------------------------------------------------------------

EMPTY_FEES = {"no_priority": 0, "low_priority": 0, "medium_priority": 0, "high_priority": 0}


def route(path, qs):
    """Return (status, json) or None for 404."""
    p = path.rstrip("/") or "/"

    if p == "/extended":
        return 200, {"server_version": "juice-explorer-api", "status": "ready", "chain_tip": {"block_height": tip()}}

    # mempool: the L2 sequencer mines every slot; nothing waits long enough to list
    if p == "/extended/v1/tx/mempool":
        limit, offset = page(qs)
        return 200, list_result(limit, offset, 0, [])
    if p == "/extended/v1/tx/mempool/stats":
        return 200, {"tx_type_counts": {"token_transfer": 0, "smart_contract": 0, "contract_call": 0, "poison_microblock": 0},
                     "tx_simple_fee_averages": {}, "tx_ages": {}, "tx_byte_sizes": {}}
    if p == "/extended/v2/mempool/fees":
        return 200, {"all": EMPTY_FEES, "token_transfer": EMPTY_FEES, "contract_call": EMPTY_FEES, "smart_contract": EMPTY_FEES}

    if p == "/extended/v1/tx":
        limit, offset = page(qs)
        where = "WHERE json_extract(body, '$.type') != 'coinbase'" if HIDE_COINBASE else ""
        total = q1(f"SELECT COUNT(*) n FROM txs {where}")["n"]
        rows = q(f"SELECT body FROM txs {where} ORDER BY height DESC, tx_index DESC LIMIT ? OFFSET ?", (limit, offset))
        return 200, list_result(limit, offset, total, [tx_obj(r["body"]) for r in rows])

    m = re.fullmatch(r"/extended/v1/tx/block/([^/]+)", p)
    if m:
        limit, offset = page(qs)
        bid = bare(m.group(1))
        total = q1("SELECT COUNT(*) n FROM txs WHERE block_id = ?", (bid,))["n"]
        rows = q("SELECT body FROM txs WHERE block_id = ? ORDER BY tx_index LIMIT ? OFFSET ?", (bid, limit, offset))
        return 200, list_result(limit, offset, total, [tx_obj(r["body"]) for r in rows])

    m = re.fullmatch(r"/extended/v1/tx/([^/]+)", p)
    if m:
        tx = tx_by_id(m.group(1))
        return (200, tx) if tx else (404, {"error": "could not find transaction by ID", "tx_id": m.group(1)})

    if p == "/extended/v2/burn-blocks":
        limit, offset = page(qs, 20)
        total = q1("SELECT COUNT(*) n FROM blocks")["n"]
        rows = q("SELECT * FROM blocks ORDER BY height DESC LIMIT ? OFFSET ?", (limit, offset))
        return 200, list_result(limit, offset, total, [burn_block(b) for b in rows])

    m = re.fullmatch(r"/extended/v2/burn-blocks/([^/]+)/blocks", p)
    if m:
        limit, offset = page(qs, 20)
        b = block_row(m.group(1))
        if not b:
            return 404, {"error": "burn block not found"}
        res = [block_v2(b)] if offset == 0 else []
        return 200, list_result(limit, offset, 1, res)

    m = re.fullmatch(r"/extended/v2/burn-blocks/([^/]+)", p)
    if m:
        b = block_row(m.group(1))
        return (200, burn_block(b)) if b else (404, {"error": "burn block not found"})

    if p == "/extended/v2/blocks":
        limit, offset = page(qs, 20)
        total = q1("SELECT COUNT(*) n FROM blocks")["n"]
        rows = q("SELECT * FROM blocks ORDER BY height DESC LIMIT ? OFFSET ?", (limit, offset))
        return 200, list_result(limit, offset, total, [block_v2(b) for b in rows])

    m = re.fullmatch(r"/extended/v2/blocks/([^/]+)", p)
    if m:
        b = block_row(m.group(1))
        return (200, block_v2(b)) if b else (404, {"error": "block not found"})

    if p == "/extended/v1/block":
        limit, offset = page(qs, 20)
        total = q1("SELECT COUNT(*) n FROM blocks")["n"]
        rows = q("SELECT * FROM blocks ORDER BY height DESC LIMIT ? OFFSET ?", (limit, offset))
        return 200, list_result(limit, offset, total, [block_v1(b) for b in rows])

    m = re.fullmatch(r"/extended/v1/block/by_height/(\d+)", p)
    if m:
        b = block_row(m.group(1))
        return (200, block_v1(b)) if b else (404, {"error": "block not found"})

    m = re.fullmatch(r"/extended/v1/block/([^/]+)", p)
    if m:
        b = block_row(m.group(1))
        return (200, block_v1(b)) if b else (404, {"error": "block not found"})

    m = re.fullmatch(r"/extended/v1/contract/([^/]+)", p)
    if m:
        c = contract(m.group(1))
        return (200, c) if c else (404, {"error": "contract not found"})

    m = re.fullmatch(r"/extended/v1/address/([^/]+)/balances", p)
    if m:
        return 200, {"stx": stx_balance(m.group(1)), "fungible_tokens": {}, "non_fungible_tokens": {}}

    m = re.fullmatch(r"/extended/v1/address/([^/]+)/stx", p)
    if m:
        return 200, stx_balance(m.group(1))

    m = re.fullmatch(r"/extended/v1/address/([^/]+)/nonces", p)
    if m:
        n = account(m.group(1))["nonce"]
        return 200, {"last_executed_tx_nonce": n - 1 if n > 0 else None, "last_mempool_tx_nonce": None,
                     "possible_next_nonce": n, "detected_missing_nonces": [], "detected_mempool_nonces": []}

    m = re.fullmatch(r"/extended/v2/addresses/([^/]+)/transactions/([^/]+)/events", p)
    if m:
        limit, offset = page(qs)
        return 200, list_result(limit, offset, 0, [])

    m = re.fullmatch(r"/extended/v2/addresses/([^/]+)/transactions", p)
    if m:
        address = m.group(1)
        limit, offset = page(qs)
        total = q1("SELECT COUNT(*) n FROM addr WHERE address = ?", (address,))["n"]
        rows = q(
            "SELECT t.body FROM addr a JOIN txs t ON t.txid = a.txid AND t.height = a.height "
            "WHERE a.address = ? ORDER BY a.height DESC, a.tx_index DESC LIMIT ? OFFSET ?",
            (address, limit, offset),
        )
        return 200, list_result(limit, offset, total, [addr_tx_entry(tx_obj(r["body"]), address) for r in rows])

    m = re.fullmatch(r"/extended/v1/address/([^/]+)/transactions(_with_transfers)?", p)
    if m:
        address = m.group(1)
        limit, offset = page(qs)
        total = q1("SELECT COUNT(*) n FROM addr WHERE address = ?", (address,))["n"]
        rows = q(
            "SELECT t.body FROM addr a JOIN txs t ON t.txid = a.txid AND t.height = a.height "
            "WHERE a.address = ? ORDER BY a.height DESC, a.tx_index DESC LIMIT ? OFFSET ?",
            (address, limit, offset),
        )
        txs = [tx_obj(r["body"]) for r in rows]
        if m.group(2):
            txs = [{"tx": t, "stx_sent": "0", "stx_received": "0", "stx_transfers": []} for t in txs]
        return 200, list_result(limit, offset, total, txs)

    if p in ("/extended/v1/tokens/nft/holdings", "/extended/v1/tokens/nft/history"):
        limit, offset = page(qs)
        return 200, list_result(limit, offset, 0, [])

    m = re.fullmatch(r"/extended/v1/search/(.+)", p)
    if m:
        from urllib.parse import unquote
        return search(unquote(m.group(1)))

    return None


def tip():
    r = q1("SELECT MAX(height) h FROM blocks")
    return r["h"] if r else 0


class Handler(BaseHTTPRequestHandler):
    server_version = "juice-explorer-api"

    def _send(self, status, obj):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "public, max-age=5")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        try:
            r = route(u.path, parse_qs(u.query))
        except sqlite3.Error as e:
            return self._send(503, {"error": "index unavailable", "detail": str(e)})
        except Exception as e:  # never leak a stack trace, never crash the server
            return self._send(500, {"error": "internal error", "detail": type(e).__name__})
        if r is None:
            return self._send(404, {"error": "not found", "path": u.path})
        self._send(*r)

    def log_message(self, fmt, *args):
        pass  # quiet; nginx keeps the access log


if __name__ == "__main__":
    srv = ThreadingHTTPServer((ADDR, PORT), Handler)
    srv.daemon_threads = True
    print(f"juice-explorer-api on {ADDR}:{PORT}, index {DB}, node {NODE}", flush=True)
    srv.serve_forever()
