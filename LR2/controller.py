import time

import psycopg
from psycopg import errors

from model import Model, TABLES, PRIMARY_KEYS, PARENTS
from view import View


class Controller:
    def __init__(self):
        self.view = View()
        # модель створюється після введення пароля
        self.model = None

    def run(self):
        # підключення до бази даних
        password = self.view.get_password()
        try:
            self.model = Model(password)
        except psycopg.Error:
            self.view.show_message(
                "Не вдалося підключитися до PostgreSQL. Перевірте пароль і чи запущено сервер."
            )
            return
        self.view.show_message("Підключено до бази даних")

        # пункт меню - метод
        actions = {
            "1": self.show_table,
            "2": self.add_data,
            "3": self.edit_data,
            "4": self.delete_data,
            "5": self.generate,
            "6": self.search,
        }
        # меню показується поки вибір не 0
        while True:
            choice = self.view.show_menu()
            if choice == "0":
                break
            if choice in actions:
                actions[choice]()
            else:
                self.view.show_message("Немає такого пункту меню")

        self.model.close()
        self.view.show_message("Роботу завершено")

    # вибір таблиці за номером зі списку
    def choose_table(self):
        choice = self.view.choose_table(TABLES)
        # перевірка коректності номера
        if choice.isdigit() and 1 <= int(choice) <= len(TABLES):
            return TABLES[int(choice) - 1]
        self.view.show_message("Немає такої таблиці")
        return None

    # функція введення цілого числа
    def ask_int(self, prompt):
        while True:
            value = self.view.ask(prompt)
            if value.isdigit():
                return int(value)
            self.view.show_message("Потрібно ввести ціле невід'ємне число")

    # функція введення первинного ключа
    def ask_key(self, table):
        return [self.ask_int(col) for col in PRIMARY_KEYS[table]]

    # обробка помилок
    def error_message(self, error, deleting=False):
        # скасування невдалої операції
        self.model.rollback()
        # порушення зовнішнього ключа
        if isinstance(error, errors.ForeignKeyViolation):
            # при видаленні на запис посилаються інші таблиці
            if deleting:
                return "Запис не можна вилучити, бо на нього посилаються записи в інших таблицях."
            # при додаванні чи редагуванні вказаного батьківського запису немає
            return "Пов'язаного запису з таким ID не існує (порушення зовнішнього ключа)."
        # такий первинний ключ уже є
        if isinstance(error, errors.UniqueViolation):
            return "Запис з таким ключем уже існує."
        # обов'язкове поле залишили порожнім
        if isinstance(error, errors.NotNullViolation):
            return f"Поле {error.diag.column_name} не може бути порожнім."
        # значення не відповідає типу поля
        if isinstance(error, psycopg.DataError):
            return "Некоректне значення. Перевірте тип і формат (дата РРРР-ММ-ДД)."
        return "Помилка бази даних. Операцію не виконано."

    # перегляд даних
    def show_table(self):
        table = self.choose_table()
        if table is None:
            return
        columns, rows = self.model.get_table_data(table)
        self.view.show_table(columns, rows)

    # додавання даних
    def add_data(self):
        table = self.choose_table()
        if table is None:
            return
        names = []
        values = []
        # значення вводиться для кожного стовпця таблиці
        for name, data_type in self.model.get_columns(table):
            value = self.view.ask(f"{name} ({data_type})")
            names.append(name)
            # порожнє введення = NULL
            values.append(value if value != "" else None)
        try:
            self.model.insert_data(table, names, values)
            self.view.show_message("Запис додано")
        except psycopg.Error as e:
            self.view.show_message(self.error_message(e))

    # редагування даних
    def edit_data(self):
        table = self.choose_table()
        if table is None:
            return
        # пошук запису за первинним ключем
        key = self.ask_key(table)
        columns, rows = self.model.get_row(table, key)
        if not rows:
            self.view.show_message("Запис не знайдено")
            return
        # показ поточних значень
        self.view.show_table(columns, rows)
        self.view.show_message("Введіть нові значення (Enter - залишити як є)")

        names = []
        values = []
        for name in columns:
            # первинний ключ не змінюється
            if name in PRIMARY_KEYS[table]:
                continue
            value = self.view.ask(name)
            # оновлюються поля де ввели нове значення
            if value != "":
                names.append(name)
                values.append(value)
        if not names:
            self.view.show_message("Змін немає")
            return
        try:
            self.model.update_data(table, key, names, values)
            self.view.show_message("Запис оновлено")
        except psycopg.Error as e:
            self.view.show_message(self.error_message(e))

    # видалення даних
    def delete_data(self):
        table = self.choose_table()
        if table is None:
            return
        key = self.ask_key(table)
        # чи існує запис
        columns, rows = self.model.get_row(table, key)
        if not rows:
            self.view.show_message("Запис не знайдено")
            return
        try:
            self.model.delete_data(table, key)
            self.view.show_message("Запис вилучено")
        except psycopg.Error as e:
            # deleting=True - щоб повідомлення було саме про вилучення
            self.view.show_message(self.error_message(e, deleting=True))

    # генерація даних
    def generate(self):
        table = self.choose_table()
        if table is None:
            return
        # дочірню таблицю можна генерувати лише коли батьківські не порожні
        empty = [parent for parent in PARENTS.get(table, []) if
            self.model.is_empty(parent)]
        if empty:
            self.view.show_message("Спочатку заповніть таблиці: " + ", ".join(empty))
            return
        n = self.ask_int("Скільки рядків згенерувати")
        try:
            count = self.model.generate(table, n)
            self.view.show_message(f"Додано {count} рядків")
        except psycopg.Error as e:
            self.view.show_message(self.error_message(e))

    # пошук
    def search(self):
        choice = self.view.show_search_menu()
        if choice == "1":
            method = self.model.search_orders
            params = (
                self.view.ask("Дата замовлення від (РРРР-ММ-ДД)"),
                self.view.ask("Дата замовлення до (РРРР-ММ-ДД)"),
            )
        elif choice == "2":
            method = self.model.search_sales
            params = (
                self.view.ask("Ціна продукту від"),
                self.view.ask("Ціна продукту до"),
            )
        elif choice == "3":
            surname = self.view.ask("Прізвище (наприклад Sh%)")
            has_email = self.view.ask("Має email (1 - так, 0 - ні)")
            while has_email not in ("1", "0"):
                self.view.show_message("Введіть 1 або 0")
                has_email = self.view.ask("Має email (1 - так, 0 - ні)")
            method = self.model.search_clients
            params = (surname, has_email == "1")
        else:
            return

        try:
            # вимір часу виконання запиту
            start = time.perf_counter()
            columns, rows = method(*params)
            ms = (time.perf_counter() - start) * 1000
        except psycopg.Error as e:
            self.view.show_message(self.error_message(e))
            return

        self.view.show_table(columns, rows)
        self.view.show_message(f"Знайдено {len(rows)} рядків")
        self.view.show_message(f"Час виконання запиту: {ms:.2f} мс")