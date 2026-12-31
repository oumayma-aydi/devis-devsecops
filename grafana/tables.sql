-- Lancé par PostgreSQL à son premier démarrage : il crée les tables et lit les CSV.
CREATE TABLE executions (
    date timestamptz, commit text, execution text PRIMARY KEY, decision text, integrite text
);
CREATE TABLE controles (
    execution text REFERENCES executions, controle text, regle text, resultat text, detail text
);
CREATE TABLE vulnerabilites (
    execution text REFERENCES executions, severite text, correctif text, nombre integer
);

-- Quelle exigence chaque contrôle aide à respecter. C'est mon interprétation (voir README).
-- RTS : règlement délégué (UE) 2024/1774, qui complète DORA.
CREATE TABLE referentiel (controle text PRIMARY KEY, iso text, dora text);
INSERT INTO referentiel VALUES
    ('Secrets (Gitleaks)',                'A.5.17',        'Art. 9(4)(d)'),
    ('Vulnérabilités de l''image (Trivy)', 'A.8.8',         'Art. 25(1)'),
    ('Exceptions',                        'A.8.8',         'RTS art. 3'),
    ('Inventaire (Syft)',                 'A.5.9, A.5.21', 'Art. 8'),
    ('Second avis (Grype)',               'A.8.8',         'Art. 25(1)'),
    ('Code (Semgrep)',                    'A.8.28',        'RTS art. 16(3)'),
    ('Dockerfile (Hadolint)',             'A.8.9',         'RTS art. 11(2)'),
    ('Infrastructure (Checkov)',          'A.8.9',         'RTS art. 11(2)');

COPY executions FROM '/donnees/executions.csv' (FORMAT csv, HEADER);
COPY controles FROM '/donnees/controles.csv' (FORMAT csv, HEADER);
COPY vulnerabilites FROM '/donnees/vulnerabilites.csv' (FORMAT csv, HEADER);

-- Grafana peut seulement lire.
CREATE ROLE lecteur LOGIN;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO lecteur;
