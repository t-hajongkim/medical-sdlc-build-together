CREATE SCHEMA training;
CREATE TABLE training.images (
    patient_key text NOT NULL,
    age integer NOT NULL CHECK (age BETWEEN 0 AND 120),
    sex text NOT NULL CHECK (sex IN ('F', 'M')),
    view_position text NOT NULL CHECK (view_position IN ('AP', 'PA')),
    findings_label text NOT NULL CHECK (findings_label IN ('No Finding', 'Effusion', 'Nodule'))
);

CREATE SCHEMA llm;
CREATE VIEW llm.hospital AS
    SELECT patient_key, age, sex, view_position, findings_label FROM training.images;

REVOKE ALL ON DATABASE medical FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE medical TO llm_reader;
GRANT USAGE ON SCHEMA llm TO llm_reader;
GRANT SELECT ON llm.hospital TO llm_reader;
ALTER ROLE llm_reader SET default_transaction_read_only = on;
