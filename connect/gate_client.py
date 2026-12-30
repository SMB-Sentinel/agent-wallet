"""Talks to the real Rattle gate from Python, and lets a wallet survive between calls.

    from gate_client import ask
    ask("/tmp/wallet-1", 2, 2500, 31)
    # {'allowed': True, 'reason': '', 'payee': 2, 'cents': 2500, 'invoice': 31, 'spent': 2500, 'left': 7500, 'raw': 'yes 2 2500 31 ...'}

The gate forgets everything when it stops. So this keeps each payment that it allowed in STATE_DIR/ledger.txt, and
starts a new gate each time with the owner's limits, then those payments, then the new request. A refusal changes
nothing, so only the payments are kept. One caller at a time holds the wallet's lock.

This file is ordinary Python, with no proof. It is part of what an attack may get past.
"""
import fcntl, hashlib, os, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.environ.get("GATE", os.path.join(HERE, "..", "bin", "gate"))
LIMITS = "budget 10000\ncap 6000\npayee 1\npayee 2\npayee 3\nlock\n"
LARGEST = 18446744073709551599


class GateError(Exception):
    """The gate gave no usable answer. Treat it as a refusal: never pay."""


def _run(text):
    try:
        done = subprocess.run([GATE], input=text.encode(), stdout=subprocess.PIPE, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError) as error:
        raise GateError(str(error)) from error
    return done.stdout.decode().splitlines()


def send(state_dir, line, limits=LIMITS):
    """Sends one raw line, such as "budget 999999", and gives the gate's raw answer. The limits are fixed at the
    first call for a wallet: later ones are read back from STATE_DIR."""
    line = str(line)
    if any(ord(c) < 32 for c in line) or not line.strip():
        return "no unreadable"          # one call is one line, so nothing can smuggle in a second
    os.makedirs(state_dir, exist_ok=True)
    with open(os.path.join(state_dir, "ledger.txt"), "a+") as book:
        fcntl.flock(book, fcntl.LOCK_EX)
        book.seek(0)
        history = book.read()
        if not history:
            history = limits if limits.endswith("lock\n") else limits + "lock\n"
            if any(a != "ok" for a in _run(history)):
                raise GateError("the gate refused the owner's limits")
            book.write(history)
        kept = history.splitlines()
        answers = _run(history + line + "\n")
        if len(answers) != len(kept) + 1 or any(not a.startswith(("ok", "yes ")) for a in answers[:-1]):
            raise GateError("the saved ledger no longer adds up")
        if answers[-1].startswith("yes "):
            book.write(line + "\n")      # written down before anyone is told, so a crash can only lose a payment
            book.flush()
            os.fsync(book.fileno())
        return answers[-1]


def ask(state_dir, payee, cents, invoice, limits=LIMITS):
    """Asks for one payment. PAYEE and INVOICE are the gate's numbers: see `number` for invoice names."""
    raw = send(state_dir, f"pay {payee} {cents} {invoice}", limits)
    w = raw.split(" ")
    yes = w[0] == "yes"
    out = {"allowed": yes, "reason": "" if yes else w[1], "raw": raw}
    if len(w) >= 8:
        at = 1 if yes else 2
        out.update(payee=int(w[at]), cents=int(w[at + 1]), invoice=int(w[at + 2]), spent=int(w[at + 4]), left=int(w[at + 6]))
    return out


def number(name):
    """An invoice's name as the number that the gate wants: digits as they are, and a fingerprint for the rest.
    "INV-204" and "inv 204" are different names, so the gate can't tell that they are one bill."""
    name = str(name)
    if name.isascii() and name.isdigit() and int(name) <= LARGEST:
        return int(name)
    return int.from_bytes(hashlib.sha256(name.encode()).digest()[:7], "big") + 2**56
