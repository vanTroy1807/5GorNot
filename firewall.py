from datetime import datetime


def do_block():
    print(f"[{datetime.now().strftime('%H:%M:%S')}] BLOCK DOWNLOADS")


def do_unblock():
    print(f"[{datetime.now().strftime('%H:%M:%S')}] UNBLOCK DOWNLOADS")
