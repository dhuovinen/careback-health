-- Which button brought a visitor to the waitlist (WLT-07): header, hero, closing, about. Not personal data; only the
-- first join is kept, like the rest of the row. Older rows have none.
ALTER TABLE app.waitlist ADD COLUMN source text;
