-- Questions for scripts/backend-local.sh (#266): easy to grade without an AI call
-- (options or an exact text answer). Local throwaway database only.
WITH q(question, options, answer, topic, category, difficulty, language) AS (VALUES
  ('Which planet is known as the Red Planet?', '{"a":"Venus","b":"Mars","c":"Saturn"}'::jsonb, '"b"'::jsonb, 'Space', 'science', 'easy', 'en'),
  ('How many legs does a spider have?', '{"a":"Eight","b":"Six","c":"Ten"}', '"a"', 'Animals', 'science', 'medium', 'en'),
  ('Which ocean is the largest?', '{"a":"Atlantic","b":"Indian","c":"Pacific"}', '"c"', 'Oceans', 'geography', 'medium', 'en'),
  ('Which gas do plants take in from the air?', '{"a":"Carbon dioxide","b":"Helium","c":"Neon"}', '"a"', 'Plants', 'science', 'medium', 'en'),
  ('What is the capital of France?', NULL, '"Paris"', 'Capitals', 'geography', 'medium', 'en'),
  ('What is frozen water called?', NULL, '"Ice"', 'Water', 'science', 'medium', 'en'),
  ('Ktorá rieka tečie cez Bratislavu?', '{"a":"Váh","b":"Dunaj","c":"Hron"}', '"b"', 'Rieky', 'geography', 'medium', 'sk'),
  ('Ktoré mesto je hlavným mestom Slovenska?', '{"a":"Bratislava","b":"Košice","c":"Nitra"}', '"a"', 'Mestá', 'geography', 'medium', 'sk'),
  ('Koľko strán má trojuholník?', '{"a":"Tri","b":"Štyri","c":"Päť"}', '"a"', 'Tvary', 'science', 'medium', 'sk')
)
INSERT INTO questions (id, question, type, possible_answers, correct_answer, alternative_answers, topic,
  category, difficulty, tags, language_dependent, language, source, source_url, review_status, embedding,
  embedding_model, embedding_dim, usage_count, created_at, explanation, user_ratings)
SELECT gen_random_uuid(), question, CASE WHEN options IS NULL THEN 'text' ELSE 'text_multichoice' END, options,
  answer, '[]', topic, category, difficulty, '[]', false, language, 'local-seed',
  'https://en.wikipedia.org/', 'approved',
  (SELECT array_agg(random() - 0.5 + 0 * row_number)::vector
     FROM (SELECT row_number() OVER () + length(q.question) AS row_number FROM generate_series(1, 1536)) d),
  'local-seed', 1536, 0, now(), 'Local seed question.', '{}'
FROM q;
