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

COPY executions FROM '/donnees/executions.csv' (FORMAT csv, HEADER);
COPY controles FROM '/donnees/controles.csv' (FORMAT csv, HEADER);
COPY vulnerabilites FROM '/donnees/vulnerabilites.csv' (FORMAT csv, HEADER);

-- Grafana peut seulement lire.
CREATE ROLE lecteur LOGIN;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO lecteur;
