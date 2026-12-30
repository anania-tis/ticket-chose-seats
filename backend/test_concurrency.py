
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from urllib.error import HTTPError

URL = "http://127.0.0.1:8000/orders/"
barrier = threading.Barrier(2)

def make_order(name, email):
    payload = {
        "event_id": 10,
        "seat_ids": [73],
        "buyer_name": name,
        "buyer_email": email
    }

    request = Request(
        URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    barrier.wait()

    try:
        with urlopen(request, timeout=20) as response:
            return response.status, response.read().decode("utf-8")
    except HTTPError as error:
        return error.code, error.read().decode("utf-8")

def main():
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(
                make_order,
                "Comprador A",
                "comprador.a@example.com"
            ),
            executor.submit(
                make_order,
                "Comprador B",
                "comprador.b@example.com"
            )
        ]

        for future in futures:
            status, body = future.result()
            print(f"\nHTTP {status}")
            print(body)


if __name__ == "__main__":
    main()
