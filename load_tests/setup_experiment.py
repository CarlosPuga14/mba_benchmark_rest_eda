import psycopg

def reset_and_seed_databases():
    print("Starting database reset for new experiment")

    # 1 Clean checkout DB
    with psycopg.connect("dbname=db_checkout user=user_checkout password=pass_checkout host=127.0.0.1 port=5432") as conn:
        conn.execute("TRUNCATE TABLE orders_order CASCADE;")

    # 2 Clean payment DB
    with psycopg.connect("dbname=db_payment user=user_payment password=pass_payment host=127.0.0.1 port=5434") as conn:
        conn.execute("TRUNCATE TABLE billing_payment CASCADE;")

    # Clean and seed storage DB
    with psycopg.connect("dbname=db_storage user=user_storage password=pass_storage host=127.0.0.1 port=5433") as conn:
        conn.execute("TRUNCATE TABLE inventory_stockreservation, inventory_product CASCADE;")
        conn.execute("INSERT INTO inventory_product (sku, name, available_quantity) VALUES (%s, %s, %s);", ("NOTEBOOK-01", "Notebook Benchmark", 100000))
        conn.execute("INSERT INTO inventory_product (sku, name, available_quantity) VALUES (%s, %s, %s);", ("LIMITED-01", "Unique item", 1))

    print("Databases cleaned and seeded")

    return 

if __name__ == "__main__": 
    reset_and_seed_databases()
