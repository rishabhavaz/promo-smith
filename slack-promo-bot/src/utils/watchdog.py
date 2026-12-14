"""Exit the process when the Slack Socket Mode connection is stuck, so Railway restarts the bot.

slack_sdk's built-in client can wedge in a reconnect loop (outage of 2026-12-14): every new
connection gets dropped within a second while the process stays alive and Railway shows Online.
"""
import os
import threading
import time


def exit_if_stuck(client, limit=180, every=15, die=os._exit):
    """Healthy = connected on the same session as the previous check.

    A wedged client is either disconnected or on a fresh session every check, so after
    `limit` seconds of that we exit and let Railway (restartPolicyType ALWAYS) start a clean process.
    """
    # ponytail: process restart is the recovery; swap for a different Socket Mode adapter if it fires often
    last_sid, bad_since = None, None
    while True:
        time.sleep(every)
        sid = client.session_id() if client.is_connected() else None
        if sid and sid == last_sid:
            bad_since = None
        elif bad_since is None:
            bad_since = time.monotonic()
        elif time.monotonic() - bad_since > limit:
            print(f"Slack connection unhealthy for {limit}s+, exiting so Railway restarts the bot", flush=True)
            die(1)
            return
        last_sid = sid


def start(client):
    threading.Thread(target=exit_if_stuck, args=(client,), daemon=True).start()


if __name__ == "__main__":
    class Fake:
        def __init__(self, sids): self.sids = iter(sids)
        def is_connected(self): return True
        def session_id(self): return next(self.sids)

    def run(sids):
        exited = []
        t = threading.Thread(target=exit_if_stuck, args=(Fake(sids),),
                             kwargs=dict(limit=0.05, every=0.01, die=exited.append), daemon=True)
        t.start(); t.join(0.5)
        return exited

    assert run(f"s{i}" for i in range(1000)) == [1], "new session every check (wedged) must exit"
    assert run(["a"] * 1000) == [], "stable session must not exit"
    assert run(["a", "b"] + ["b"] * 1000) == [], "one normal reconnect must not exit"
    print("watchdog self-check ok")
