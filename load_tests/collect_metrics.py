import subprocess
import psycopg

def collect_consistency_metrics():
    print("\n" + "=" * 60)
    print("Consistency Logic Report (2nd Metric)")
    print("=" * 60)

    with psycopg.connect("db_name=db_checkout user=user_checkout password=pass_checkout host=127.0.0.1 port=5432") as conn:
        rows = conn.execute("SELECT architecture_mode, status, COUNT(*) FROM orders_order GROUP BY architecture_mode, status ORDER BY architecture_mode, status;").fetchall()

        print("\n[Checkout DB - Orders]: ")
        for mode, status, count in rows:
            print(f"    - Mode {mode:4} | Status: {status:16} | Total: {count}")

    with psycopg.connect("db_name=db_storage user=user_storage password=pass_storage host=127.0.0.1 port=5433") as conn:
        products = conn.execute("SELECT sku, available_quantity FROM inventory_product ORDER BY sku;").fetchall()
        reservations = conn.execute("SELECT status, COUNT(*) FROM inventory_stockreservation GROUP BY status;").fetchall()

        print("\n[Storage DB - Balance and Reservations]")
        for sku, qty in products:
            print(f"    - SKU: {sku:12} | Current Balance: {qty}")

        for status, count in reservations:
            print(f"    - Reservation: {status:12} | Total: {count}")

    with psycopg.connect("db_name=db_payment user=user_payment password=pass_payment host=127.0.0.1 port=5434") as conn:
        payments = conn.execute("SELECT status, COUNT(*) FROM billing_payment GROUP BY status;").fetchall()

        print("\n[Payment DB - Transactions]")
        for status, count in payments:
            print(f" - Payment: {status:10} | Total: {count}")

def collect_code_complexity():
    print("\n" + "=" * 60)
    print("Structural Metrics: Loc and McCabe (5th Metric)")
    print("=" * 60)

    modules = [
        "gateway_checkout",
        "module_storage",
        "module_payment",
        "module_notification"
    ]

    for mod in modules:
        print(f"\n --- Module: {mod} ---")
        subprocess.run(["randon", "cc", f"../{mod}", "-a", "-s"], check=False)
        subprocess.run(["randon", "raw", f"../{mod}", "-s"], check=False)


if __name__ == "__main__":
    collect_consistency_metrics()
    collect_code_complexity()
