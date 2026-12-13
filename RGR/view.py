from decimal import Decimal


class View:
    def get_password(self):
        return input("Пароль до PostgreSQL: ")

    # головне меню
    def show_menu(self):
        print("\nМеню:")
        print("1. Перегляд таблиці")
        print("2. Додати дані")
        print("3. Редагувати дані")
        print("4. Видалити дані")
        print("5. Згенерувати дані")
        print("6. Пошук")
        print("0. Вихід")
        return input("Виберіть пункт: ")

    # список таблиць
    def choose_table(self, tables):
        print("\nТаблиці:")
        for i, name in enumerate(tables, start=1):
            print(f"{i}. {name}")
        return input("Номер таблиці: ")

    # меню пошуку
    def show_search_menu(self):
        print("\nПошук:")
        print("1. Замовлення за період")
        print("2. Продажі у кожній категорії продуктів в заданому діапазоні цін")
        print("3. Клієнти за прізвищем і наявністю email")
        print("0. Назад")
        return input("Виберіть пункт: ")

    # запит значення в користувача
    def ask(self, prompt):
        return input(prompt + ": ")

    # виведення таблиці
    def show_table(self, columns, rows):
        # значення переводимо в текст, NULL показуємо порожнім
        data = [["" if value is None else str(value) for value in row] for row in rows]
        # ширина стовпця = найдовше значення в ньому (або назва стовпця)
        widths = [len(col) for col in columns]
        for row in data:
            for i, value in enumerate(row):
                widths[i] = max(widths[i], len(value))

        line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
        print()
        print(line)
        print("| " + " | ".join(col.ljust(w) for col, w in zip(columns, widths)) + " |")
        print(line)
        for row, values in zip(rows, data):
            cells = []
            for value, text, w in zip(row, values, widths):
                # числа вирівнюємо праворуч, текст ліворуч
                if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
                    cells.append(text.rjust(w))
                else:
                    cells.append(text.ljust(w))
            print("| " + " | ".join(cells) + " |")
        print(line)

    # виведення повідомлення
    def show_message(self, message):
        print(message)
