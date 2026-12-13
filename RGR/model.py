import psycopg
from psycopg import sql

# таблиці БД
TABLES = [
    "client", "client_phone_number", "client_email_address",
    "delivery", "product", "order", "order/product"
]

# первинні ключі таблиць
PRIMARY_KEYS = {
    "client": ["clientID"],
    "client_phone_number": ["client_phone_numberID"],
    "client_email_address": ["client_email_addressID"],
    "delivery": ["deliveryID"],
    "product": ["productID"],
    "order": ["orderID"],
    "order/product": ["orderID", "productID"],
}

# батьківські таблиці які мають бути заповнені перед генерацією дочірньої
PARENTS = {
    "client_phone_number": ["client"],
    "client_email_address": ["client"],
    "order": ["client", "delivery"],
    "order/product": ["order", "product"],
}


class Model:
    # підключення до БД
    def __init__(self, password):
        self.conn = psycopg.connect(
            host="localhost",
            port="5432",
            dbname="postgres",
            user="postgres",
            password=password,
        )

    # закриття з'єднання
    def close(self):
        self.conn.close()

    # скасування змін після помилки, інакше наступні запити не виконаються
    def rollback(self):
        self.conn.rollback()

    def where_key(self, table_name):
        # умова where за первинним ключем таблиці
        return sql.SQL(" AND ").join(
            sql.SQL("{} = %s").format(sql.Identifier(col)) for col in
                PRIMARY_KEYS[table_name]
        )

    # перевірка, чи таблиця порожня
    def is_empty(self, table_name):
        query = sql.SQL("SELECT NOT EXISTS (SELECT 1 FROM {})").format(
            sql.Identifier(table_name)
        )
        with self.conn.cursor() as cursor:
            cursor.execute(query)
            return cursor.fetchone()[0]

    # перегляд даних
    def get_table_data(self, table_name):
        query = sql.SQL("SELECT * FROM {} ORDER BY 1").format(
            sql.Identifier(table_name)
        )
        with self.conn.cursor() as cursor:
            cursor.execute(query)
            columns = [col.name for col in cursor.description]
            return columns, cursor.fetchall()

    # назви та типи стовпців таблиці
    def get_columns(self, table_name):
        query = """SELECT column_name, data_type
                   FROM information_schema.columns
                   WHERE table_schema = 'public' \
                     AND table_name = %s
                   ORDER BY ordinal_position"""
        with self.conn.cursor() as cursor:
            cursor.execute(query, (table_name,))
            return cursor.fetchall()

    # один запис за первинним ключем
    def get_row(self, table_name, key):
        query = sql.SQL("SELECT * FROM {} WHERE {}").format(
            sql.Identifier(table_name), self.where_key(table_name)
        )
        with self.conn.cursor() as cursor:
            cursor.execute(query, key)
            columns = [col.name for col in cursor.description]
            return columns, cursor.fetchall()

    # вставка даних
    def insert_data(self, table_name, columns, values):
        # рядок "%s, %s, ..." - по одному %s на кожен стовпець
        placeholders = ", ".join(["%s"] * len(columns))
        query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(table_name),
            sql.SQL(", ").join(map(sql.Identifier, columns)),
            sql.SQL(placeholders),
        )
        with self.conn.cursor() as cursor:
            cursor.execute(query, values)
            self.conn.commit()

    # редагування даних
    def update_data(self, table_name, key, columns, values):
        query = sql.SQL("UPDATE {} SET {} WHERE {}").format(
            sql.Identifier(table_name),
            sql.SQL(", ").join(
                sql.SQL("{} = %s").format(sql.Identifier(col)) for col in columns
            ),
            self.where_key(table_name),
        )
        with self.conn.cursor() as cursor:
            cursor.execute(query, values + key)
            self.conn.commit()
            return cursor.rowcount

    # видалення даних
    def delete_data(self, table_name, key):
        query = sql.SQL("DELETE FROM {} WHERE {}").format(
            sql.Identifier(table_name), self.where_key(table_name)
        )
        with self.conn.cursor() as cursor:
            cursor.execute(query, key)
            self.conn.commit()
            return cursor.rowcount

    # генерація даних: вибір потрібного методу за назвою таблиці
    def generate(self, table_name, n):
        generators = {
            "client": self.generate_client,
            "client_phone_number": self.generate_phones,
            "client_email_address": self.generate_emails,
            "delivery": self.generate_delivery,
            "product": self.generate_product,
            "order": self.generate_order,
            "order/product": self.generate_order_product,
        }
        return generators[table_name](n)

    # генерація клієнтів
    def generate_client(self, n):
        # ім'я та прізвище випадково вибираються з масиву
        query = """
                INSERT INTO client ("clientID", name, surname)
                SELECT m.max_id + gs,
                       (ARRAY['Olena', 'Ivan', 'Mariia', 'Andrii', 'Iryna', 'Oleh', \
                        'Sofiia', 'Taras']) [trunc(random() * 8)::int + 1],
                   (ARRAY['Shevchenko', 'Kovalenko', 'Bondarenko', 'Melnyk', 'Tkachenko', 'Shpak', 'Vasyliuk', 'Moroz'])
                       [trunc(random() * 8)::int + 1]
                FROM generate_series(1, %s) AS gs, (SELECT COALESCE (MAX ("clientID"), 0) AS max_id FROM client) AS m \
                """
        with self.conn.cursor() as cursor:
            cursor.execute(query, (n,))
            self.conn.commit()
            return cursor.rowcount

    # генерація доставки
    def generate_delivery(self, n):
        # адреса з частин, вибраних з масивів; ціна і дата випадкові
        query = """
                INSERT INTO delivery ("deliveryID", address, price, datetime)
                SELECT m.max_id + gs,
                       'Ukraine, ' || (ARRAY['Kyiv', 'Kharkiv', 'Lviv', 'Odesa', 'Dnipro'])[trunc(random() * 5)::int + 1]
                       || ', ' || (ARRAY['Shevchenka', 'Franka', 'Sadova', 'Soborna', 'Kashtanova'])[trunc(random() * 5)::int + 1]
                       || ' St., ' || (trunc(random() * 150)::int + 1),
                   round((random() * 500 + 50)::numeric, 2),
                   date_trunc('second', timestamp '2022-01-01' + random() * interval '5 years')
                FROM generate_series(1, %s) AS gs, (SELECT COALESCE (MAX ("deliveryID"), 0) AS max_id FROM delivery) AS m \
                """
        with self.conn.cursor() as cursor:
            cursor.execute(query, (n,))
            self.conn.commit()
            return cursor.rowcount

    # генерація продуктів
    def generate_product(self, n):
        # назва з випадкових літер і числа, категорія з масиву
        query = """
                INSERT INTO product ("productID", price, name, category)
                SELECT m.max_id + gs,
                       round((random() * 1000 + 5):: numeric, 2),
                       'product ' || chr(trunc(65 + random() * 25)::int) || \
                       chr(trunc(65 + random() * 25)::int)
                           || \
                       trunc(random() * 1000)::int, (ARRAY['vegetables', 'fruits', 'dairy', 'electronic', 'cosmetics'])[trunc(random() * 5)::int + 1]
                FROM generate_series(1, %s) AS gs, (SELECT COALESCE (MAX ("productID"), 0) AS max_id FROM product) AS m \
                """
        with self.conn.cursor() as cursor:
            cursor.execute(query, (n,))
            self.conn.commit()
            return cursor.rowcount

    # генерація номерів телефону
    def generate_phones(self, n):
        # клієнт - випадковий з наявних, номер +380 і 9 випадкових цифр
        query = """
                INSERT INTO client_phone_number ("client_phone_numberID", "clientID", "phone number")
                SELECT m.max_id + g.gs, \
                       c."clientID",
                       '+380' || (100000000 + trunc(random() * 900000000)::bigint)
                FROM (SELECT gs, \
                             trunc(random() * (SELECT COUNT(*) FROM client)) ::int + 1 AS num
                      FROM generate_series(1, %s) AS gs) AS g
                         JOIN (SELECT row_number() OVER (ORDER BY "clientID") AS num, "clientID" FROM client) AS c
                              ON c.num = g.num,
                     (SELECT COALESCE(MAX("client_phone_numberID"), 0) AS max_id \
                      FROM client_phone_number) AS m \
                """
        with self.conn.cursor() as cursor:
            cursor.execute(query, (n,))
            self.conn.commit()
            return cursor.rowcount

    # генерація ел. пошт
    def generate_emails(self, n):
        # email з імені та прізвища клієнта, номер запису - щоб адреси не повторювалися
        query = """
                INSERT INTO client_email_address ("client_email_addressID", "clientID", "email address")
                SELECT m.max_id + g.gs, \
                       c."clientID",
                       lower(c.name || '.' || c.surname) || (m.max_id + g.gs) || \
                       '@example.com'
                FROM (SELECT gs, \
                             trunc(random() * (SELECT COUNT(*) FROM client)) ::int + 1 AS num
                      FROM generate_series(1, %s) AS gs) AS g
                         JOIN (SELECT row_number() OVER (ORDER BY "clientID") AS num, "clientID", name, surname
                               FROM client) AS c
                              ON c.num = g.num,
                     (SELECT COALESCE(MAX("client_email_addressID"), 0) AS max_id \
                      FROM client_email_address) AS m \
                """
        with self.conn.cursor() as cursor:
            cursor.execute(query, (n,))
            self.conn.commit()
            return cursor.rowcount

    # генерація замовлень
    def generate_order(self, n):
        # клієнт і доставка - випадкові з наявних, статус з масиву
        query = """
                INSERT INTO "order" ("orderID", "clientID", "deliveryID", datetime, status)
                SELECT m.max_id + g.gs, \
                       c."clientID", \
                       d."deliveryID",
                       date_trunc('second', timestamp '2022-01-01' + \
                                            random() * interval '5 years'),
                       (ARRAY['new', 'on the way', 'delivered', 'cancelled'])[trunc(random() * 4)::int + 1]
                FROM (SELECT gs, trunc(random() * (SELECT COUNT (*) FROM client)):: int + 1 AS client_num, trunc(random() * (SELECT COUNT (*) FROM delivery)):: int + 1 AS delivery_num
                    FROM generate_series(1, %s) AS gs) AS g
                    JOIN (SELECT row_number() OVER (ORDER BY "clientID") AS num, "clientID" FROM client) AS c
                ON c.num = g.client_num
                    JOIN (SELECT row_number() OVER (ORDER BY "deliveryID") AS num, "deliveryID" FROM delivery) AS d
                    ON d.num = g.delivery_num,
                    (SELECT COALESCE (MAX ("orderID"), 0) AS max_id FROM "order") AS m \
                """
        with self.conn.cursor() as cursor:
            cursor.execute(query, (n,))
            self.conn.commit()
            return cursor.rowcount

    # генерація зв'язку між замовленнями та продуктами
    def generate_order_product(self, n):
        # пара (orderID, productID) - первинний ключ, тому повтори відкидаються
        query = """
                INSERT INTO "order/product" ("orderID", "productID", quantity)
                SELECT pairs."orderID", \
                       pairs."productID", \
                       trunc(random() * 10) ::int + 1
                FROM (SELECT DISTINCT o."orderID", p."productID" \
                      FROM (SELECT trunc(random() * (SELECT COUNT(*) FROM "order"))::int + 1 AS order_num, trunc(random() * (SELECT COUNT(*) FROM product)) ::int + 1 AS product_num \
                            FROM generate_series(1, %s * 2)) AS g \
                               JOIN (SELECT row_number() OVER (ORDER BY "orderID") AS num, "orderID" FROM "order") AS o \
                                    ON o.num = g.order_num \
                               JOIN (SELECT row_number() OVER (ORDER BY "productID") AS num, "productID" FROM product) AS p \
                                    ON p.num = g.product_num) AS pairs
                WHERE NOT EXISTS (SELECT 1 \
                                  FROM "order/product" op
                                  WHERE op."orderID" = pairs."orderID" \
                                    AND op."productID" = pairs."productID")
                ORDER BY random()
                    LIMIT %s \
                """
        with self.conn.cursor() as cursor:
            cursor.execute(query, (n, n))
            self.conn.commit()
            return cursor.rowcount

    # пошук замовлень
    def search_orders(self, date_from, date_to):
        # замовлення в діапазоні дат разом з клієнтом і адресою доставки
        query = """
                SELECT o."orderID", c.surname, c.name, o.datetime, o.status, d.address
                FROM "order" o
                         JOIN client c ON c."clientID" = o."clientID"
                         JOIN delivery d ON d."deliveryID" = o."deliveryID"
                WHERE o.datetime BETWEEN %s AND %s
                ORDER BY o.datetime \
                """
        with self.conn.cursor() as cursor:
            cursor.execute(query, (date_from, date_to))
            columns = [col.name for col in cursor.description]
            return columns, cursor.fetchall()

    # пошук продажів
    def search_sales(self, price_from, price_to):
        # продажі по категоріях для продуктів з ціною в діапазоні
        query = """
                SELECT p.category,
                       COUNT(*)                   AS positions,
                       SUM(op.quantity)           AS items,
                       SUM(op.quantity * p.price) AS revenue
                FROM product p
                         JOIN "order/product" op ON op."productID" = p."productID"
                WHERE p.price BETWEEN %s AND %s
                GROUP BY p.category
                ORDER BY revenue DESC \
                """
        with self.conn.cursor() as cursor:
            cursor.execute(query, (price_from, price_to))
            columns = [col.name for col in cursor.description]
            return columns, cursor.fetchall()

    # пошук клієнтів
    def search_clients(self, surname, has_email):
        # клієнти за шаблоном прізвища і наявністю email (True/False)
        query = """
                SELECT c."clientID", \
                       c.surname, \
                       c.name, \
                       COUNT(e."client_email_addressID") AS emails
                FROM client c
                         LEFT JOIN client_email_address e ON e."clientID" = c."clientID"
                WHERE c.surname LIKE %s
                  AND EXISTS (SELECT 1 \
                              FROM client_email_address x \
                              WHERE x."clientID" = c."clientID") = %s
                GROUP BY c."clientID"
                ORDER BY c."clientID" \
                """
        with self.conn.cursor() as cursor:
            cursor.execute(query, (surname, has_email))
            columns = [col.name for col in cursor.description]
            return columns, cursor.fetchall()
