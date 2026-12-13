-- перевірка тригера order_product_audit

-- пошук замовлення з двома продуктами
SELECT "orderID" FROM "order/product"
GROUP BY "orderID" HAVING COUNT(*) = 2
ORDER BY "orderID" LIMIT 1;

-- пошук не скасованого замовлення з одним продуктом
SELECT op."orderID", op."productID", o.status
FROM "order/product" op
JOIN "order" o ON o."orderID" = op."orderID"
WHERE o.status <> 'cancelled'
  AND op."orderID" IN (SELECT "orderID" FROM "order/product"
                       GROUP BY "orderID" HAVING COUNT(*) = 1)
ORDER BY op."orderID" LIMIT 1;


-- Приклад 1. INSERT: додавання продукту до замовлення
-- початкові дані
SELECT op.*, p.price FROM "order/product" op
JOIN product p ON p."productID" = op."productID"
WHERE op."orderID" = 1;

INSERT INTO "order/product" ("orderID", "productID", quantity) VALUES (1, 3, 3);

SELECT * FROM order_log ORDER BY changed_at DESC LIMIT 1;


-- Приклад 2. DELETE: вилучення одного з продуктів (замовлення не порожнє)
DELETE FROM "order/product" WHERE "orderID" = 1 AND "productID" = 3;

SELECT * FROM order_log ORDER BY changed_at DESC LIMIT 1;


-- Приклад 3. гранична ситуація: вилучення останнього продукту
-- (ділення на 0 обробляється в EXCEPTION, замовлення скасовується,
-- повідомлення NOTICE видно на вкладці Messages)
SELECT "orderID", status FROM "order" WHERE "orderID" = 2;

DELETE FROM "order/product" WHERE "orderID" = 2 AND "productID" = 2;

SELECT * FROM order_log ORDER BY changed_at DESC LIMIT 1;
SELECT "orderID", status FROM "order" WHERE "orderID" = 2;


-- Приклад 4. помилкова ситуація: неіснуюче замовлення
-- зовнішній ключ відхиляє вставку, транзакція скасовується разом з записом журналу
INSERT INTO "order/product" ("orderID", "productID", quantity) VALUES (999999, 1, 1);


-- діагностування: тригери таблиці order/product
SELECT tgname, pg_get_triggerdef(oid) AS definition
FROM pg_trigger
WHERE tgrelid = '"order/product"'::regclass
AND NOT tgisinternal;
