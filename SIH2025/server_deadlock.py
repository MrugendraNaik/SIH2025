# server_multi.py
import socket, threading, sys
from collections import defaultdict, deque

HOST = "127.0.0.1"
PORT = 5002

# resource -> (holder_txn_id, holder_ts, holder_sock)
locks = {}
# resource -> deque[(txn_ts, txn_id, sock)]
wait_queues = defaultdict(deque)

# socket -> (txn_id, txn_ts)
client_meta = {}
# txn_id -> set(resources held)
held_by_txn = defaultdict(set)

glob_lock = threading.Lock()

def send_line(sock, line: str):
    try:
        sock.sendall((line + "\n").encode("utf-8"))
    except Exception:
        pass

def try_grant_next(resource: str):
    """Grant resource to the OLDEST waiter (smallest ts) when it frees up."""
    if not wait_queues[resource]:
        return
    oldest_idx = min(range(len(wait_queues[resource])),
                     key=lambda i: wait_queues[resource][i][0])
    txn_ts, txn_id, sock = wait_queues[resource][oldest_idx]
    wait_queues[resource].remove((txn_ts, txn_id, sock))
    locks[resource] = (txn_id, txn_ts, sock)
    held_by_txn[txn_id].add(resource)
    send_line(sock, f"GRANTED {resource}")

def handle_lock(txn_id, txn_ts, resource, sock):
    with glob_lock:
        # Free resource
        if resource not in locks:
            locks[resource] = (txn_id, txn_ts, sock)
            held_by_txn[txn_id].add(resource)
            send_line(sock, f"GRANTED {resource}")
            return

        holder_id, holder_ts, holder_sock = locks[resource]

        # Re-entrant only if SAME connection (same socket)
        if holder_id == txn_id and holder_sock is sock:
            send_line(sock, f"GRANTED {resource}")
            return

        # Wait–Die rule: older waits, younger dies
        if txn_ts < holder_ts:
            wait_queues[resource].append((txn_ts, txn_id, sock))
            send_line(sock, f"WAIT {resource}")
        else:
            send_line(sock, f"ABORT {resource}")

def handle_unlock(txn_id, resource):
    with glob_lock:
        if resource in locks and locks[resource][0] == txn_id:
            # free and attempt to grant to oldest waiter
            del locks[resource]
            held_by_txn[txn_id].discard(resource)
            try_grant_next(resource)

def cleanup_client(sock):
    with glob_lock:
        meta = client_meta.pop(sock, None)
        if not meta:
            return
        txn_id, txn_ts = meta

        # Release all held resources of this txn
        for r in list(held_by_txn[txn_id]):
            if r in locks and locks[r][0] == txn_id:
                del locks[r]
                try_grant_next(r)
        held_by_txn.pop(txn_id, None)

        # Remove from wait queues
        for r in list(wait_queues.keys()):
            wait_queues[r] = deque([(ts, tid, s) for (ts, tid, s) in wait_queues[r]
                                    if not (tid == txn_id and s is sock)])

def client_thread(sock, addr):
    try:
        f = sock.makefile("r")
        first = f.readline()
        if not first:
            sock.close(); return
        parts = first.strip().split()
        if len(parts) != 3 or parts[0] != "HELLO":
            send_line(sock, "ERROR expected: HELLO <txn_id> <txn_ts>")
            sock.close(); return
        txn_id = parts[1]
        try:
            txn_ts = int(parts[2])
        except:
            send_line(sock, "ERROR txn_ts must be integer epoch_ms")
            sock.close(); return

        with glob_lock:
            client_meta[sock] = (txn_id, txn_ts)

        send_line(sock, "OK HELLO")

        for line in f:
            line = line.strip()
            if not line:
                continue
            cmd = line.split()
            op = cmd[0].upper()

            if op == "LOCK" and len(cmd) == 2:
                handle_lock(txn_id, txn_ts, cmd[1], sock)

            elif op == "UNLOCK" and len(cmd) == 2:
                handle_unlock(txn_id, cmd[1])
                send_line(sock, f"OK UNLOCK {cmd[1]}")

            elif op == "END":
                # Release everything and close
                with glob_lock:
                    for r in list(held_by_txn[txn_id]):
                        if r in locks and locks[r][0] == txn_id:
                            del locks[r]
                            try_grant_next(r)
                    held_by_txn.pop(txn_id, None)
                send_line(sock, "OK END")
                break

            elif op == "STATE":
                with glob_lock:
                    snapshot = {
                        "locks": {r: (hid, hts) for r, (hid, hts, _) in locks.items()},
                        "queues": {r: [(ts, tid) for (ts, tid, _) in q] for r, q in wait_queues.items()},
                        "held_by_txn": {t: sorted(list(rs)) for t, rs in held_by_txn.items()}
                    }
                send_line(sock, "STATE " + str(snapshot))
            else:
                send_line(sock, "ERROR unknown_command")

    except Exception as e:
        print(f"[{addr}] error:", e)
    finally:
        cleanup_client(sock)
        try: sock.close()
        except: pass

def main():
    print(f"Lock Manager (Wait–Die, multi-resource) on {HOST}:{PORT}")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((HOST, PORT))
        s.listen(64)
        while True:
            cs, addr = s.accept()
            threading.Thread(target=client_thread, args=(cs, addr), daemon=True).start()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nServer shutting down."); sys.exit(0)
