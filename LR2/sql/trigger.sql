-- журнал змін складу замовлень
CREATE TABLE order_log (
    order_id int, operation text, product_id int, quantity int,
    total numeric, avg_price numeric, note text,
    changed_at timestamptz DEFAULT now()
);

-- тригерна функція: після вилучення або додавання продукту в замовленні
-- перераховує суму замовлення і записує зміну в журнал;
-- якщо з замовлення вилучено останній продукт, воно скасовується
CREATE FUNCTION log_order_product_change()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    v_order_id int;
    v_product_id int;
    v_quantity int;
    v_total numeric := 0;
    v_items int := 0;
    v_avg_price numeric;
    v_note text;
    v_item RECORD;
    -- курсор по продуктах замовлення (v_order_id береться в момент OPEN)
    c CURSOR FOR SELECT op.quantity, p.price
        FROM "order/product" op
        JOIN product p ON p."productID" = op."productID"
        WHERE op."orderID" = v_order_id;
BEGIN
    -- рядок, який змінився: OLD при DELETE, NEW при INSERT
    IF TG_OP = 'DELETE' THEN
        v_order_id := OLD."orderID";
        v_product_id := OLD."productID";
        v_quantity := OLD.quantity;
    ELSIF TG_OP = 'INSERT' THEN
        v_order_id := NEW."orderID";
        v_product_id := NEW."productID";
        v_quantity := NEW.quantity;
    END IF;

    -- сума і кількість одиниць товару в замовленні після зміни
    OPEN c;
    LOOP
        FETCH c INTO v_item;
        EXIT WHEN NOT FOUND;
        v_total := v_total + v_item.quantity * v_item.price;
        v_items := v_items + v_item.quantity;
    END LOOP;
    CLOSE c;

    -- середня ціна одиниці товару; у порожньому замовленні ділення на 0
    BEGIN
        v_avg_price := round(v_total / v_items, 2);
        v_note := CASE TG_OP
                      WHEN 'DELETE' THEN 'product removed'
                      ELSE 'product added'
                  END;
    EXCEPTION WHEN division_by_zero THEN
        -- вилучено останній продукт: порожнє замовлення скасовується
        RAISE NOTICE 'Замовлення % порожнє, статус змінено на cancelled', v_order_id;
        UPDATE "order" SET status = 'cancelled' WHERE "orderID" = v_order_id;
        v_note := 'last product removed, order cancelled';
    END;

    INSERT INTO order_log(order_id, operation, product_id, quantity, total, avg_price, note)
    VALUES (v_order_id, TG_OP, v_product_id, v_quantity, v_total, v_avg_price, v_note);

    -- для AFTER результат ігнорується
    RETURN NULL;
END;
$$;

CREATE TRIGGER order_product_audit
AFTER DELETE OR INSERT ON "order/product"
FOR EACH ROW
EXECUTE FUNCTION log_order_product_change();
