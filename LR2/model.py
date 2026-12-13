from sqlalchemy import (
    URL, Column, DateTime, ForeignKey, Integer, Numeric, String, cast,
    create_engine, func, select, text
)
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, declarative_base, relationship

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

# базовий клас для всіх ORM-класів
Base = declarative_base()


# ORM-класи: один клас = одна таблиця
class Client(Base):
    __tablename__ = "client"

    clientID = Column(Integer, primary_key=True)
    name = Column(String(50), nullable=False)
    surname = Column(String(50), nullable=False)

    # 1:M - телефони, email і замовлення клієнта
    # passive_deletes="all" - при вилученні клієнта ORM не чіпає дочірні записи,
    # тому спрацьовує обмеження NO ACTION у самій БД
    phones = relationship("Phone", back_populates="client", passive_deletes="all")
    emails = relationship("Email", back_populates="client", passive_deletes="all")
    orders = relationship("Order", back_populates="client", passive_deletes="all")


class Phone(Base):
    __tablename__ = "client_phone_number"

    client_phone_numberID = Column(Integer, primary_key=True)
    clientID = Column(Integer, ForeignKey("client.clientID"), nullable=False)
    # назва стовпця з пробілом, тому атрибут названо інакше
    phone_number = Column("phone number", String(16), nullable=False)

    client = relationship("Client", back_populates="phones")


class Email(Base):
    __tablename__ = "client_email_address"

    client_email_addressID = Column(Integer, primary_key=True)
    clientID = Column(Integer, ForeignKey("client.clientID"), nullable=False)
    email_address = Column("email address", String(100))

    client = relationship("Client", back_populates="emails")


class Delivery(Base):
    __tablename__ = "delivery"

    deliveryID = Column(Integer, primary_key=True)
    address = Column(String(200), nullable=False)
    price = Column(Numeric, nullable=False)
    datetime = Column(DateTime, nullable=False)

    # 1:M - одна доставка може бути в кількох замовленнях
    orders = relationship("Order", back_populates="delivery", passive_deletes="all")


class Product(Base):
    __tablename__ = "product"

    productID = Column(Integer, primary_key=True)
    price = Column(Numeric, nullable=False)
    name = Column(String(50), nullable=False)
    category = Column(String(50), nullable=False)

    # рядки замовлень з цим продуктом
    items = relationship("OrderProduct", back_populates="product", passive_deletes="all")


class Order(Base):
    __tablename__ = "order"

    orderID = Column(Integer, primary_key=True)
    clientID = Column(Integer, ForeignKey("client.clientID"), nullable=False)
    deliveryID = Column(Integer, ForeignKey("delivery.deliveryID"), nullable=False)
    datetime = Column(DateTime, nullable=False)
    status = Column(String(20), nullable=False)

    client = relationship("Client", back_populates="orders")
    delivery = relationship("Delivery", back_populates="orders")
    # продукти замовлення з кількістю
    items = relationship("OrderProduct", back_populates="order", passive_deletes="all")


# M:M між замовленнями і продуктами через таблицю order/product
# (клас-асоціація, бо в зв'язку є власне поле quantity)
class OrderProduct(Base):
    __tablename__ = "order/product"

    orderID = Column(Integer, ForeignKey("order.orderID"), primary_key=True)
    productID = Column(Integer, ForeignKey("product.productID"), primary_key=True)
    quantity = Column(Integer, nullable=False)

    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="items")


# назва таблиці - ORM-клас
CLASSES = {
    "client": Client,
    "client_phone_number": Phone,
    "client_email_address": Email,
    "delivery": Delivery,
    "product": Product,
    "order": Order,
    "order/product": OrderProduct,
}


class Model:
    # підключення до БД
    def __init__(self, password):
        url = URL.create(
            "postgresql+psycopg",
            host="localhost",
            port=5432,
            database="postgres",
            username="postgres",
            password=password,
        )
        self.engine = create_engine(url)
        # перевірка підключення, помилка передається контролеру як помилка psycopg
        try:
            self.engine.connect().close()
        except DBAPIError as e:
            raise e.orig
        self.session = Session(self.engine)

    # закриття з'єднання
    def close(self):
        self.session.close()
        self.engine.dispose()

    # скасування змін після помилки, інакше наступні запити не виконаються
    def rollback(self):
        self.session.rollback()

    # назва стовпця в БД - назва атрибута в класі
    def attributes(self, table_name):
        mapper = CLASSES[table_name].__mapper__
        return {col.name: attr for attr, col in mapper.columns.items()}

    # перевірка, чи таблиця порожня
    def is_empty(self, table_name):
        query = select(CLASSES[table_name]).limit(1)
        return self.session.scalars(query).first() is None

    # перегляд даних
    def get_table_data(self, table_name):
        cls = CLASSES[table_name]
        attrs = self.attributes(table_name)
        query = select(cls).order_by(*cls.__mapper__.primary_key)
        objects = self.session.scalars(query).all()
        rows = [tuple(getattr(obj, attr) for attr in attrs.values()) for obj in objects]
        return list(attrs.keys()), rows

    # назви та типи стовпців таблиці
    def get_columns(self, table_name):
        table = CLASSES[table_name].__table__
        return [(col.name, col.type.compile(self.engine.dialect)) for col in table.columns]

    # один запис за первинним ключем
    def get_row(self, table_name, key):
        attrs = self.attributes(table_name)
        obj = self.session.get(CLASSES[table_name], key)
        if obj is None:
            return list(attrs.keys()), []
        return list(attrs.keys()), [tuple(getattr(obj, attr) for attr in attrs.values())]

    # вставка даних
    def insert_data(self, table_name, columns, values):
        attrs = self.attributes(table_name)
        obj = CLASSES[table_name]()
        for col, value in zip(columns, values):
            setattr(obj, attrs[col], value)
        try:
            self.session.add(obj)
            self.session.commit()
        except DBAPIError as e:
            raise e.orig

    # редагування даних
    def update_data(self, table_name, key, columns, values):
        attrs = self.attributes(table_name)
        obj = self.session.get(CLASSES[table_name], key)
        if obj is None:
            return 0
        for col, value in zip(columns, values):
            setattr(obj, attrs[col], value)
        try:
            self.session.commit()
        except DBAPIError as e:
            raise e.orig
        return 1

    # видалення даних
    def delete_data(self, table_name, key):
        obj = self.session.get(CLASSES[table_name], key)
        if obj is None:
            return 0
        try:
            self.session.delete(obj)
            self.session.commit()
        except DBAPIError as e:
            raise e.orig
        return 1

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
                FROM generate_series(1, :n) AS gs, (SELECT COALESCE (MAX ("clientID"), 0) AS max_id FROM client) AS m \
                """
        try:
            result = self.session.execute(text(query), {"n": n})
            self.session.commit()
        except DBAPIError as e:
            raise e.orig
        return result.rowcount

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
                FROM generate_series(1, :n) AS gs, (SELECT COALESCE (MAX ("deliveryID"), 0) AS max_id FROM delivery) AS m \
                """
        try:
            result = self.session.execute(text(query), {"n": n})
            self.session.commit()
        except DBAPIError as e:
            raise e.orig
        return result.rowcount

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
                FROM generate_series(1, :n) AS gs, (SELECT COALESCE (MAX ("productID"), 0) AS max_id FROM product) AS m \
                """
        try:
            result = self.session.execute(text(query), {"n": n})
            self.session.commit()
        except DBAPIError as e:
            raise e.orig
        return result.rowcount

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
                      FROM generate_series(1, :n) AS gs) AS g
                         JOIN (SELECT row_number() OVER (ORDER BY "clientID") AS num, "clientID" FROM client) AS c
                              ON c.num = g.num,
                     (SELECT COALESCE(MAX("client_phone_numberID"), 0) AS max_id \
                      FROM client_phone_number) AS m \
                """
        try:
            result = self.session.execute(text(query), {"n": n})
            self.session.commit()
        except DBAPIError as e:
            raise e.orig
        return result.rowcount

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
                      FROM generate_series(1, :n) AS gs) AS g
                         JOIN (SELECT row_number() OVER (ORDER BY "clientID") AS num, "clientID", name, surname
                               FROM client) AS c
                              ON c.num = g.num,
                     (SELECT COALESCE(MAX("client_email_addressID"), 0) AS max_id \
                      FROM client_email_address) AS m \
                """
        try:
            result = self.session.execute(text(query), {"n": n})
            self.session.commit()
        except DBAPIError as e:
            raise e.orig
        return result.rowcount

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
                    FROM generate_series(1, :n) AS gs) AS g
                    JOIN (SELECT row_number() OVER (ORDER BY "clientID") AS num, "clientID" FROM client) AS c
                ON c.num = g.client_num
                    JOIN (SELECT row_number() OVER (ORDER BY "deliveryID") AS num, "deliveryID" FROM delivery) AS d
                    ON d.num = g.delivery_num,
                    (SELECT COALESCE (MAX ("orderID"), 0) AS max_id FROM "order") AS m \
                """
        try:
            result = self.session.execute(text(query), {"n": n})
            self.session.commit()
        except DBAPIError as e:
            raise e.orig
        return result.rowcount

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
                            FROM generate_series(1, (:n * 2))) AS g \
                               JOIN (SELECT row_number() OVER (ORDER BY "orderID") AS num, "orderID" FROM "order") AS o \
                                    ON o.num = g.order_num \
                               JOIN (SELECT row_number() OVER (ORDER BY "productID") AS num, "productID" FROM product) AS p \
                                    ON p.num = g.product_num) AS pairs
                WHERE NOT EXISTS (SELECT 1 \
                                  FROM "order/product" op
                                  WHERE op."orderID" = pairs."orderID" \
                                    AND op."productID" = pairs."productID")
                ORDER BY random()
                    LIMIT :n \
                """
        try:
            result = self.session.execute(text(query), {"n": n})
            self.session.commit()
        except DBAPIError as e:
            raise e.orig
        return result.rowcount

    # пошук замовлень
    def search_orders(self, date_from, date_to):
        # замовлення в діапазоні дат разом з клієнтом і адресою доставки
        query = (
            select(Order.orderID, Client.surname, Client.name,
                   Order.datetime, Order.status, Delivery.address)
            .join(Order.client)
            .join(Order.delivery)
            # введений рядок перетворюється на тип timestamp засобами БД
            .where(Order.datetime.between(cast(date_from, DateTime),
                                          cast(date_to, DateTime)))
            .order_by(Order.datetime)
        )
        try:
            result = self.session.execute(query)
        except DBAPIError as e:
            raise e.orig
        return list(result.keys()), result.all()

    # пошук продажів
    def search_sales(self, price_from, price_to):
        # продажі по категоріях для продуктів з ціною в діапазоні
        revenue = func.sum(OrderProduct.quantity * Product.price).label("revenue")
        query = (
            select(Product.category,
                   func.count().label("positions"),
                   func.sum(OrderProduct.quantity).label("items"),
                   revenue)
            .join(Product.items)
            .where(Product.price.between(cast(price_from, Numeric),
                                         cast(price_to, Numeric)))
            .group_by(Product.category)
            .order_by(revenue.desc())
        )
        try:
            result = self.session.execute(query)
        except DBAPIError as e:
            raise e.orig
        return list(result.keys()), result.all()

    # пошук клієнтів
    def search_clients(self, surname, has_email):
        # клієнти за шаблоном прізвища і наявністю email (True/False)
        query = (
            select(Client.clientID, Client.surname, Client.name,
                   func.count(Email.client_email_addressID).label("emails"))
            .outerjoin(Client.emails)
            .where(Client.surname.like(surname))
            .where(Client.emails.any() == has_email)
            .group_by(Client.clientID)
            .order_by(Client.clientID)
        )
        try:
            result = self.session.execute(query)
        except DBAPIError as e:
            raise e.orig
        return list(result.keys()), result.all()
