-- Schema Learner Success -- aligne sur les retours d'Ousseynou (19 aout 2026).
--
-- Trois principes, tenus par la base elle-meme et pas seulement par le code :
--
--   1. Rien de derive n'est stocke. Absences, connexions, progression et
--      projets livres se calculent (voir la vue en fin de fichier).
--   2. Le lien apprenant <-> cohorte passe par `inscription`, pas par une
--      colonne : un apprenant peut changer de cohorte ou en refaire une.
--   3. La connexion appartient a `utilisateur`, la presence a `seance`.
--      La table `activite_quotidienne` de la v1 a disparu.
--
-- Le fichier est idempotent : le rejouer sur une base deja creee ne casse rien.

-- --------------------------------------------------------------------------
-- Types
-- --------------------------------------------------------------------------

DO $$ BEGIN
    CREATE TYPE type_action AS ENUM ('appel', 'entretien', 'autre');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE cause_desengagement AS ENUM (
        'financiere', 'technique', 'personnelle',
        'familiale', 'motivationnelle', 'autre');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE niveau_score AS ENUM ('vert', 'orange', 'rouge');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE motif_cloture AS ENUM ('intervention', 'retour_au_vert', 'manuelle');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- Migration des bases creees avant l'ajout de 'manuelle' : le bloc ci-dessus
-- ne touche pas un type deja existant.
ALTER TYPE motif_cloture ADD VALUE IF NOT EXISTS 'manuelle';

-- --------------------------------------------------------------------------
-- Identites
-- --------------------------------------------------------------------------

-- Le compte : qui est la personne et comment elle se connecte. Mentors et
-- apprenants sont tous des utilisateurs, ce qui evite de dupliquer nom et
-- identifiant dans deux tables.
CREATE TABLE IF NOT EXISTS utilisateur (
    id                     SERIAL PRIMARY KEY,
    identifiant            VARCHAR(60)  NOT NULL UNIQUE,
    nom                    VARCHAR(120) NOT NULL,
    email                  VARCHAR(160) UNIQUE,
    -- NULL = compte sans connexion possible (un apprenant importe, par
    -- exemple). Jamais le mot de passe en clair : seulement son hachage bcrypt.
    mot_de_passe_hash      VARCHAR(120),
    -- Mis a jour a chaque authentification reussie. C'est ici que vit la
    -- connexion, comme demande.
    derniere_connexion_le  TIMESTAMPTZ
);

-- Le journal des connexions : `derniere_connexion_le` donne la derniere, cette
-- table donne le compte sur une periode. Le scoring a besoin des deux.
CREATE TABLE IF NOT EXISTS connexion (
    id              BIGSERIAL PRIMARY KEY,
    utilisateur_id  INTEGER     NOT NULL REFERENCES utilisateur(id) ON DELETE CASCADE,
    connecte_le     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS mentor (
    id              SERIAL PRIMARY KEY,
    utilisateur_id  INTEGER NOT NULL UNIQUE REFERENCES utilisateur(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS apprenant (
    id              SERIAL PRIMARY KEY,
    utilisateur_id  INTEGER     NOT NULL UNIQUE REFERENCES utilisateur(id) ON DELETE CASCADE,
    reference       VARCHAR(20) NOT NULL UNIQUE
);

-- --------------------------------------------------------------------------
-- Cohortes et rattachements
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS cohorte (
    id          SERIAL PRIMARY KEY,
    nom         VARCHAR(120) NOT NULL UNIQUE,
    date_debut  DATE,
    date_fin    DATE
);

-- Remplace la colonne `cohorte_id` de la v1. `sortie_le IS NULL` marque
-- l'inscription en cours : l'historique des cohortes precedentes est conserve.
CREATE TABLE IF NOT EXISTS inscription (
    apprenant_id  INTEGER NOT NULL REFERENCES apprenant(id) ON DELETE CASCADE,
    cohorte_id    INTEGER NOT NULL REFERENCES cohorte(id)   ON DELETE CASCADE,
    inscrit_le    DATE    NOT NULL DEFAULT CURRENT_DATE,
    sortie_le     DATE,
    PRIMARY KEY (apprenant_id, cohorte_id)
);

-- Une seule inscription en cours par apprenant : deux cohortes actives
-- rendraient la progression ambigue (progression sur quel programme ?).
CREATE UNIQUE INDEX IF NOT EXISTS inscription_en_cours_unique
    ON inscription (apprenant_id) WHERE sortie_le IS NULL;

CREATE TABLE IF NOT EXISTS mentor_cohorte (
    mentor_id   INTEGER NOT NULL REFERENCES mentor(id)  ON DELETE CASCADE,
    cohorte_id  INTEGER NOT NULL REFERENCES cohorte(id) ON DELETE CASCADE,
    PRIMARY KEY (mentor_id, cohorte_id)
);

-- --------------------------------------------------------------------------
-- Presence : la seance, et qui y etait
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS seance (
    id          BIGSERIAL PRIMARY KEY,
    cohorte_id  INTEGER NOT NULL REFERENCES cohorte(id) ON DELETE CASCADE,
    date        DATE    NOT NULL,
    intitule    VARCHAR(160),
    UNIQUE (cohorte_id, date)
);

-- Une absence n'est plus une ligne d'activite inventee : c'est une seance
-- reelle a laquelle l'apprenant n'etait pas.
CREATE TABLE IF NOT EXISTS presence (
    seance_id     BIGINT  NOT NULL REFERENCES seance(id)    ON DELETE CASCADE,
    apprenant_id  INTEGER NOT NULL REFERENCES apprenant(id) ON DELETE CASCADE,
    present       BOOLEAN NOT NULL,
    PRIMARY KEY (seance_id, apprenant_id)
);

-- --------------------------------------------------------------------------
-- Progression : les modules du programme, et ceux qui sont termines
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS module (
    id          SERIAL PRIMARY KEY,
    cohorte_id  INTEGER      NOT NULL REFERENCES cohorte(id) ON DELETE CASCADE,
    intitule    VARCHAR(160) NOT NULL,
    ordre       SMALLINT     NOT NULL,
    UNIQUE (cohorte_id, ordre)
);

CREATE TABLE IF NOT EXISTS module_termine (
    apprenant_id  INTEGER NOT NULL REFERENCES apprenant(id) ON DELETE CASCADE,
    module_id     INTEGER NOT NULL REFERENCES module(id)    ON DELETE CASCADE,
    termine_le    DATE    NOT NULL,
    PRIMARY KEY (apprenant_id, module_id)
);

-- --------------------------------------------------------------------------
-- Projets livres
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS projet (
    id          SERIAL PRIMARY KEY,
    cohorte_id  INTEGER      NOT NULL REFERENCES cohorte(id) ON DELETE CASCADE,
    intitule    VARCHAR(160) NOT NULL,
    UNIQUE (cohorte_id, intitule)
);

CREATE TABLE IF NOT EXISTS livrable (
    apprenant_id  INTEGER NOT NULL REFERENCES apprenant(id) ON DELETE CASCADE,
    projet_id     INTEGER NOT NULL REFERENCES projet(id)    ON DELETE CASCADE,
    livre_le      DATE    NOT NULL,
    PRIMARY KEY (apprenant_id, projet_id)
);

-- --------------------------------------------------------------------------
-- Suivi mentor
-- --------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS intervention (
    id              BIGSERIAL   PRIMARY KEY,
    apprenant_id    INTEGER     NOT NULL REFERENCES apprenant(id) ON DELETE CASCADE,
    mentor_id       INTEGER     NOT NULL REFERENCES mentor(id),
    type_action     type_action NOT NULL,
    cause           cause_desengagement,
    note            VARCHAR(500),
    enregistree_le  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS situation_temporaire (
    id            BIGSERIAL    PRIMARY KEY,
    apprenant_id  INTEGER      NOT NULL REFERENCES apprenant(id) ON DELETE CASCADE,
    motif         VARCHAR(120) NOT NULL CHECK (LENGTH(motif) >= 2),
    note          VARCHAR(500),
    ouverte_le    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    cloturee_le   TIMESTAMPTZ
);

-- Deux pauses simultanees pour le meme apprenant n'ont pas de sens, et
-- rendraient la cloture ambigue. L'index rend la situation impossible, meme si
-- le code se trompe.
CREATE UNIQUE INDEX IF NOT EXISTS situation_ouverte_unique
    ON situation_temporaire (apprenant_id) WHERE cloturee_le IS NULL;

-- --------------------------------------------------------------------------
-- Detection automatique : ce que le scoring seul ne peut pas savoir
-- --------------------------------------------------------------------------
--
-- Le principe « rien de derive n'est stocke » tient toujours : ces deux tables
-- ne stockent pas un score, elles stockent une *histoire*. Le score du jour se
-- recalcule ; le fait qu'un apprenant etait vert hier et rouge ce matin, non.
-- Sans cette memoire, impossible de distinguer un decrochage qui vient d'avoir
-- lieu d'une situation connue depuis trois semaines.

-- Dernier score vu par la detection, un par apprenant. C'est le point de
-- comparaison du scan suivant, rien d'autre.
CREATE TABLE IF NOT EXISTS score_observe (
    apprenant_id  INTEGER      PRIMARY KEY REFERENCES apprenant(id) ON DELETE CASCADE,
    score         niveau_score NOT NULL,
    observe_le    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- Le signalement lui-meme. `raisons` fige les regles declenchees ce jour-la :
-- les indicateurs auront bouge quand le mentor ouvrira l'alerte, et il doit
-- voir ce qui a alerte, pas ce qui est vrai maintenant.
CREATE TABLE IF NOT EXISTS alerte (
    id               BIGSERIAL    PRIMARY KEY,
    apprenant_id     INTEGER      NOT NULL REFERENCES apprenant(id) ON DELETE CASCADE,
    score            niveau_score NOT NULL,
    score_precedent  niveau_score,
    raisons          JSONB        NOT NULL DEFAULT '[]'::jsonb,
    declenchee_le    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    mise_a_jour_le   TIMESTAMPTZ,
    cloturee_le      TIMESTAMPTZ,
    motif_cloture    motif_cloture,
    traitee_par      INTEGER      REFERENCES mentor(id),
    -- Une alerte fermee dit toujours pourquoi elle l'a ete.
    CONSTRAINT alerte_cloture_coherente CHECK (
        (cloturee_le IS NULL AND motif_cloture IS NULL)
     OR (cloturee_le IS NOT NULL AND motif_cloture IS NOT NULL))
);

-- Une seule alerte ouverte par apprenant : c'est la regle qui empeche un
-- apprenant rouge depuis trois semaines de produire vingt-et-une alertes.
-- L'index la tient meme si le code se trompe.
CREATE UNIQUE INDEX IF NOT EXISTS alerte_ouverte_unique
    ON alerte (apprenant_id) WHERE cloturee_le IS NULL;

-- --------------------------------------------------------------------------
-- Index de lecture : les requetes les plus frequentes
-- --------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS connexion_par_utilisateur
    ON connexion (utilisateur_id, connecte_le DESC);
CREATE INDEX IF NOT EXISTS presence_par_apprenant
    ON presence (apprenant_id);
CREATE INDEX IF NOT EXISTS seance_par_cohorte_date
    ON seance (cohorte_id, date DESC);
CREATE INDEX IF NOT EXISTS intervention_par_apprenant
    ON intervention (apprenant_id, enregistree_le DESC);
CREATE INDEX IF NOT EXISTS module_termine_par_apprenant
    ON module_termine (apprenant_id, termine_le);
CREATE INDEX IF NOT EXISTS alerte_par_apprenant
    ON alerte (apprenant_id, declenchee_le DESC);

-- --------------------------------------------------------------------------
-- Les indicateurs : tout ce que le scoring lit
-- --------------------------------------------------------------------------
--
-- Aucun de ces cinq champs n'est stocke. Ils sont recalcules a chaque lecture,
-- ce qui les rend toujours justes et jamais modifiables a la main.
--
-- La fonction prend la date de reference en argument plutot que d'appeler
-- CURRENT_DATE : sans cela, impossible de rejouer un calcul a une date passee
-- (ni de tester sur un jeu de donnees fige). La vue juste en dessous donne le
-- raccourci du jour, pour les requetes a la main.

DROP VIEW IF EXISTS apprenant_indicateurs;
DROP FUNCTION IF EXISTS indicateurs_apprenant(date);

-- Le parametre ne s'appelle pas `reference` : la table `apprenant` a une
-- colonne de ce nom, et PostgreSQL donnerait la priorite a la colonne.
CREATE FUNCTION indicateurs_apprenant(jour_reference date DEFAULT CURRENT_DATE)
RETURNS TABLE (
    apprenant_id_interne  INTEGER,
    apprenant_id          VARCHAR,
    nom                   VARCHAR,
    cohorte               VARCHAR,
    derniere_connexion    DATE,
    nb_absences           BIGINT,
    nb_connexions         BIGINT,
    projets_livres        BIGINT,
    progression_modules   NUMERIC
)
LANGUAGE sql
STABLE
AS $$
SELECT
    a.id,
    a.reference,
    u.nom,
    c.nom,
    u.derniere_connexion_le::date,

    (SELECT COUNT(*)
       FROM presence p
       JOIN seance s ON s.id = p.seance_id
      WHERE p.apprenant_id = a.id
        AND NOT p.present
        AND s.date > jour_reference - INTERVAL '30 days'
        AND s.date <= jour_reference),

    (SELECT COUNT(*)
       FROM connexion x
      WHERE x.utilisateur_id = u.id
        AND x.connecte_le > jour_reference - INTERVAL '30 days'
        AND x.connecte_le::date <= jour_reference),

    (SELECT COUNT(*)
       FROM livrable l
      WHERE l.apprenant_id = a.id),

    -- Modules termines sur modules du programme. NULLIF evite la division par
    -- zero quand une cohorte n'a pas encore de modules declares.
    COALESCE(ROUND(100.0 * (
        SELECT COUNT(*) FROM module_termine mt
         WHERE mt.apprenant_id = a.id AND mt.termine_le <= jour_reference
    ) / NULLIF((
        SELECT COUNT(*) FROM module m WHERE m.cohorte_id = c.id
    ), 0), 2), 0)

FROM apprenant a
JOIN utilisateur u ON u.id = a.utilisateur_id
JOIN inscription i ON i.apprenant_id = a.id AND i.sortie_le IS NULL
JOIN cohorte c     ON c.id = i.cohorte_id
$$;

-- Raccourci pour les requetes a la main : les indicateurs du jour.
CREATE VIEW apprenant_indicateurs AS
SELECT * FROM indicateurs_apprenant(CURRENT_DATE);
