-- Seed data for Chinor shop bot (6 categories, 20 products, 78 sizes)
-- Run once after the bot creates tables on first startup.

BEGIN;

INSERT INTO categories (title) VALUES
    ('Shoes'),
    ('Hoodies'),
    ('T-shirts'),
    ('Jeans'),
    ('Jackets'),
    ('Dresses')
ON CONFLICT (title) DO NOTHING;

INSERT INTO products (category_id, title, description, color, gender, price, photo_id, is_active)
SELECT c.id, p.title, p.description, p.color, p.gender, p.price, NULL, TRUE
FROM (VALUES
    -- Shoes (4)
    ('Shoes', 'White sneakers', 'Leather, white sole, for every day', 'white', 'unisex', 380),
    ('Shoes', 'Black running shoes', 'Lightweight mesh running shoes with cushioned sole', 'black', 'unisex', 420),
    ('Shoes', 'Black classic shoes', 'Formal leather shoes for work and events', 'black', 'men', 450),
    ('Shoes', 'Beige ankle boots', 'Soft suede ankle boots with low heel', 'beige', 'women', 490),
    -- Hoodies (3)
    ('Hoodies', 'Black hoodie', 'Warm cotton hoodie with front pocket', 'black', 'unisex', 220),
    ('Hoodies', 'Grey zip hoodie', 'Classic zip-up hoodie for everyday wear', 'grey', 'men', 250),
    ('Hoodies', 'Cream oversized hoodie', 'Relaxed fit fleece hoodie in soft cream', 'cream', 'women', 240),
    -- T-shirts (3)
    ('T-shirts', 'Pink T-shirt with flowers', 'Light cotton T-shirt with floral print', 'pink', 'women', 95),
    ('T-shirts', 'White basic T-shirt', 'Soft everyday crew-neck cotton T-shirt', 'white', 'unisex', 90),
    ('T-shirts', 'Navy sport T-shirt', 'Breathable quick-dry training T-shirt', 'navy', 'men', 120),
    -- Jeans (3)
    ('Jeans', 'Black wide jeans', 'High-waist wide-leg denim jeans', 'black', 'women', 270),
    ('Jeans', 'Blue straight jeans', 'Classic straight-cut medium wash jeans', 'blue', 'men', 280),
    ('Jeans', 'Light blue mom jeans', 'Comfortable relaxed fit vintage jeans', 'light blue', 'women', 260),
    -- Jackets (3)
    ('Jackets', 'Black winter jacket', 'Warm padded winter jacket with hood', 'black', 'men', 550),
    ('Jackets', 'Beige trench coat', 'Mid-length belted coat for spring and autumn', 'beige', 'women', 520),
    ('Jackets', 'Olive bomber jacket', 'Casual wind-resistant bomber jacket', 'olive', 'unisex', 390),
    -- Dresses (4)
    ('Dresses', 'Blue office dress', 'Classic knee-length dress for office wear', 'blue', 'women', 340),
    ('Dresses', 'Red party dress', 'Elegant fitted dress for celebrations and parties', 'red', 'women', 460),
    ('Dresses', 'Floral summer dress', 'Light breezy dress with small floral print', 'white', 'women', 310),
    ('Dresses', 'Black knit dress', 'Soft ribbed knit midi dress for cool days', 'black', 'women', 360)
) AS p(category_title, title, description, color, gender, price)
JOIN categories c ON c.title = p.category_title
WHERE NOT EXISTS (
    SELECT 1 FROM products existing WHERE existing.title = p.title
);

INSERT INTO product_sizes (product_id, size, stock)
SELECT pr.id, s.size, s.stock
FROM (VALUES
    -- White sneakers (5)
    ('White sneakers', '38', 2),
    ('White sneakers', '40', 3),
    ('White sneakers', '41', 2),
    ('White sneakers', '42', 2),
    ('White sneakers', '43', 1),
    -- Black running shoes (4)
    ('Black running shoes', '39', 2),
    ('Black running shoes', '40', 2),
    ('Black running shoes', '41', 3),
    ('Black running shoes', '42', 2),
    -- Black classic shoes (4 — no size 45 for chat order test)
    ('Black classic shoes', '41', 2),
    ('Black classic shoes', '42', 2),
    ('Black classic shoes', '43', 1),
    ('Black classic shoes', '44', 2),
    -- Beige ankle boots (4)
    ('Beige ankle boots', '36', 2),
    ('Beige ankle boots', '37', 2),
    ('Beige ankle boots', '38', 1),
    ('Beige ankle boots', '39', 2),
    -- Black hoodie (4)
    ('Black hoodie', 'S', 3),
    ('Black hoodie', 'M', 4),
    ('Black hoodie', 'L', 1),
    ('Black hoodie', 'XL', 2),
    -- Grey zip hoodie (4)
    ('Grey zip hoodie', 'S', 2),
    ('Grey zip hoodie', 'M', 3),
    ('Grey zip hoodie', 'L', 2),
    ('Grey zip hoodie', 'XL', 1),
    -- Cream oversized hoodie (4)
    ('Cream oversized hoodie', 'XS', 2),
    ('Cream oversized hoodie', 'S', 3),
    ('Cream oversized hoodie', 'M', 2),
    ('Cream oversized hoodie', 'L', 2),
    -- Pink T-shirt with flowers (4)
    ('Pink T-shirt with flowers', 'XS', 3),
    ('Pink T-shirt with flowers', 'S', 4),
    ('Pink T-shirt with flowers', 'M', 3),
    ('Pink T-shirt with flowers', 'L', 2),
    -- White basic T-shirt (4)
    ('White basic T-shirt', 'S', 5),
    ('White basic T-shirt', 'M', 5),
    ('White basic T-shirt', 'L', 4),
    ('White basic T-shirt', 'XL', 3),
    -- Navy sport T-shirt (4)
    ('Navy sport T-shirt', 'S', 2),
    ('Navy sport T-shirt', 'M', 3),
    ('Navy sport T-shirt', 'L', 3),
    ('Navy sport T-shirt', 'XL', 2),
    -- Black wide jeans (4)
    ('Black wide jeans', 'XS', 2),
    ('Black wide jeans', 'S', 3),
    ('Black wide jeans', 'M', 2),
    ('Black wide jeans', 'L', 1),
    -- Blue straight jeans (4)
    ('Blue straight jeans', '30', 2),
    ('Blue straight jeans', '32', 3),
    ('Blue straight jeans', '34', 2),
    ('Blue straight jeans', '36', 1),
    -- Light blue mom jeans (4)
    ('Light blue mom jeans', '26', 2),
    ('Light blue mom jeans', '28', 3),
    ('Light blue mom jeans', '30', 2),
    ('Light blue mom jeans', '32', 1),
    -- Black winter jacket (4 — 1 piece of every size for race condition test)
    ('Black winter jacket', 'S', 1),
    ('Black winter jacket', 'M', 1),
    ('Black winter jacket', 'L', 1),
    ('Black winter jacket', 'XL', 1),
    -- Beige trench coat (4)
    ('Beige trench coat', 'S', 2),
    ('Beige trench coat', 'M', 2),
    ('Beige trench coat', 'L', 1),
    ('Beige trench coat', 'XL', 1),
    -- Olive bomber jacket (3)
    ('Olive bomber jacket', 'S', 2),
    ('Olive bomber jacket', 'M', 2),
    ('Olive bomber jacket', 'L', 2),
    -- Blue office dress (3 — sold out for test)
    ('Blue office dress', 'S', 0),
    ('Blue office dress', 'M', 0),
    ('Blue office dress', 'L', 0),
    -- Red party dress (4)
    ('Red party dress', 'XS', 1),
    ('Red party dress', 'S', 2),
    ('Red party dress', 'M', 2),
    ('Red party dress', 'L', 1),
    -- Floral summer dress (4)
    ('Floral summer dress', 'XS', 2),
    ('Floral summer dress', 'S', 3),
    ('Floral summer dress', 'M', 2),
    ('Floral summer dress', 'L', 1),
    -- Black knit dress (3)
    ('Black knit dress', 'S', 2),
    ('Black knit dress', 'M', 2),
    ('Black knit dress', 'L', 1)
) AS s(product_title, size, stock)
JOIN products pr ON pr.title = s.product_title
ON CONFLICT (product_id, size) DO NOTHING;

COMMIT;
