-- Варіант 10: індекси Hash і BRIN
-- кожен EXPLAIN виконувати окремо (виділити і F5), 2-3 рази, брати типовий час

-- 0. оновлення статистики після масової генерації даних
ANALYZE;

-- кількість записів
SELECT (SELECT COUNT(*) FROM "order") AS orders,
       (SELECT COUNT(*) FROM "order/product") AS order_products;

-- кореляція значень стовпців з фізичним порядком рядків
SELECT tablename, attname, n_distinct, correlation
FROM pg_stats
WHERE tablename IN ('order', 'order/product')
ORDER BY tablename, attname;


-- 1. ЗАПИТИ ДО СТВОРЕННЯ ІНДЕКСІВ

-- Q1. замовлення одного клієнта, від нових до старих
EXPLAIN (ANALYZE, BUFFERS)
SELECT "orderID", datetime, status
FROM "order"
WHERE "clientID" = 400
ORDER BY datetime DESC;

-- Q2. продажі одного продукту за статусами замовлень
EXPLAIN (ANALYZE, BUFFERS)
SELECT o.status, COUNT(*) AS orders, SUM(op.quantity) AS items
FROM "order/product" op
JOIN "order" o ON o."orderID" = op."orderID"
WHERE op."productID" = 15
GROUP BY o.status
ORDER BY items DESC;

-- Q3. кількість замовлень по днях за тиждень
EXPLAIN (ANALYZE, BUFFERS)
SELECT date_trunc('day', datetime) AS day, COUNT(*) AS orders
FROM "order"
WHERE datetime BETWEEN '2024-03-01' AND '2024-03-07'
GROUP BY day
ORDER BY day;

-- Q4. кількість замовлень клієнтів з номерами 1000-1010
EXPLAIN (ANALYZE, BUFFERS)
SELECT "clientID", COUNT(*) AS orders
FROM "order"
WHERE "clientID" BETWEEN 1000 AND 1010
GROUP BY "clientID"
ORDER BY "clientID";

-- Q5. замовлення за статусами за 2022-2025 роки
EXPLAIN (ANALYZE, BUFFERS)
SELECT status, COUNT(*) AS orders, MIN(datetime), MAX(datetime)
FROM "order"
WHERE datetime BETWEEN '2022-01-01' AND '2025-12-31'
GROUP BY status
ORDER BY orders DESC;


-- 2. HASH-ІНДЕКСИ (пошук за рівністю)
CREATE INDEX order_client_hash ON "order" USING hash ("clientID");
CREATE INDEX order_product_product_hash ON "order/product" USING hash ("productID");
ANALYZE;

-- після цього повторити Q1, Q2 (індекс використовується)
-- і Q4 (умова діапазону, hash-індекс не підходить, Seq Scan)


-- 3. BRIN-ІНДЕКС на випадкових (некорельованих) датах
CREATE INDEX order_datetime_brin ON "order" USING brin (datetime);
ANALYZE "order";

-- повторити Q3: планувальник обирає Seq Scan, бо кожен блок BRIN
-- охоплює майже весь діапазон дат

-- примусове використання індексу, щоб показати чому він невигідний
SET enable_seqscan = off;
EXPLAIN (ANALYZE, BUFFERS)
SELECT date_trunc('day', datetime) AS day, COUNT(*) AS orders
FROM "order"
WHERE datetime BETWEEN '2024-03-01' AND '2024-03-07'
GROUP BY day
ORDER BY day;
RESET enable_seqscan;

DROP INDEX order_datetime_brin;


-- 4. BRIN-ІНДЕКС після впорядкування рядків таблиці за датою
-- CLUSTER фізично переписує таблицю в порядку індексу;
-- допоміжний індекс потрібен лише для CLUSTER і одразу вилучається
CREATE INDEX order_datetime_tmp ON "order" (datetime);
CLUSTER "order" USING order_datetime_tmp;
DROP INDEX order_datetime_tmp;
ANALYZE "order";

-- кореляція datetime тепер 1
SELECT attname, correlation FROM pg_stats
WHERE tablename = 'order' AND attname = 'datetime';

-- повторити Q3 без індексу (вимірювання "до")

-- pages_per_range = 16: один запис індексу на 16 сторінок таблиці
CREATE INDEX order_datetime_brin ON "order" USING brin (datetime)
    WITH (pages_per_range = 16);
ANALYZE "order";

-- повторити Q3 (індекс використовується)
-- і Q5 (широкий діапазон, виграшу немає)

-- розміри індексів
SELECT indexrelid::regclass AS index, pg_size_pretty(pg_relation_size(indexrelid)) AS size
FROM pg_index
WHERE indrelid IN ('"order"'::regclass, '"order/product"'::regclass);
