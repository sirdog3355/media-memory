-- A dump of a database made by running v0.1.0.
PRAGMA user_version = 1;
BEGIN TRANSACTION;
CREATE TABLE events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL UNIQUE,
    media_id INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    position TEXT NOT NULL,
    created_at TEXT NOT NULL
);
INSERT INTO "events" VALUES(1,'12d49fcc-f3d4-415e-bd7d-a6008bad3a1b',1,'active','{"season": "2", "episode": "4"}','2026-12-31T08:26:19+00:00');
INSERT INTO "events" VALUES(2,'fb5d7c1a-a22b-488d-b3ed-8b275456497b',1,'active','{"season": "2", "episode": "5"}','2026-12-31T08:26:19+00:00');
INSERT INTO "events" VALUES(3,'878405cd-7366-4a75-9d6b-6af987a97080',2,'active','{"volume": "3", "chapter": "40"}','2026-12-31T08:26:20+00:00');
INSERT INTO "events" VALUES(4,'4fde454e-11b3-41f0-833a-84951c9c2838',3,'active','{"chapter": "5", "page": "120"}','2026-12-31T08:26:20+00:00');
INSERT INTO "events" VALUES(5,'652ffc1b-6be8-47ce-aad5-97b9c5bee65d',4,'planned','{}','2026-12-31T08:26:21+00:00');
INSERT INTO "events" VALUES(6,'ee3a8dab-b0cf-40fb-a0b4-ba6fa5847d2c',4,'done','{}','2020-03-05T12:00:00+00:00');
INSERT INTO "events" VALUES(8,'7594eb96-4a20-4659-afdd-882e2d992eb9',3,'active','{"chapter": "5", "page": "120"}','2021-06-07T12:00:00+00:00');
CREATE TABLE media (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    type TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
INSERT INTO "media" VALUES(1,'15439825-dfa8-4f0e-83d1-2818b0f5cac8','Severance','tv','2026-12-31T08:26:19+00:00','2026-12-31T08:26:19+00:00');
INSERT INTO "media" VALUES(2,'64f94c0e-1eca-4ae9-8192-8dc58185b705','Pokémon Adventures','manga','2026-12-31T08:26:20+00:00','2026-12-31T08:26:20+00:00');
INSERT INTO "media" VALUES(3,'792b55a3-358f-476d-88dd-d7881c219139','Dune','book','2026-12-31T08:26:20+00:00','2026-12-31T08:26:20+00:00');
INSERT INTO "media" VALUES(4,'382720a7-d2b1-429e-a17b-ce5311568601','Mad Max','movie','2026-12-31T08:26:21+00:00','2026-12-31T08:26:21+00:00');
CREATE TABLE notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL UNIQUE,
    media_id INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    status TEXT NOT NULL,
    position TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
INSERT INTO "notes" VALUES(1,'a500f02b-8d75-4c4f-b582-865762cafa94',3,'Who is the Shadout Mapes?','active','{"chapter": "5", "page": "120"}','2026-12-31T08:26:21+00:00','2026-12-31T08:26:21+00:00');
INSERT INTO "notes" VALUES(2,'78fc38a7-d1b4-497f-838f-6aa79931af6a',1,'What''s in the goat room?','active','{"season": "2", "episode": "5"}','2026-12-31T08:26:22+00:00','2026-12-31T08:26:22+00:00');
CREATE TABLE tombstones (
    uid TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    deleted_at TEXT NOT NULL
);
INSERT INTO "tombstones" VALUES('375d9533-3016-4e2a-9f1f-8ccfb2c4eb13','notes','2026-12-31T08:26:22+00:00');
INSERT INTO "tombstones" VALUES('418cd4a2-9533-41a0-b83e-5a62bdec2f01','events','2026-12-31T08:26:24+00:00');
CREATE INDEX events_media ON events(media_id, id);
CREATE INDEX notes_media ON notes(media_id, id);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('media',4);
INSERT INTO "sqlite_sequence" VALUES('events',8);
INSERT INTO "sqlite_sequence" VALUES('notes',3);
COMMIT;
