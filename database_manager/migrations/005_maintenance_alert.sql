-- Applied automatically at bot startup (DatabaseManager.apply_migrations). Must stay idempotent.

-- Shared maintenance end events so a single tracked clan with an active war notifies every bot
CREATE TABLE IF NOT EXISTS maintenance_event
(
    event_id        serial
        constraint maintenance_event_pk
            primary key,
    detected_at     timestamp   not null,
    detected_by_tag varchar(16) not null
        constraint maintenance_event_clan_clan_tag_fk
            references clan
);

CREATE TABLE IF NOT EXISTS maintenance_alert
(
    event_id integer     not null
        constraint maintenance_alert_maintenance_event_event_id_fk
            references maintenance_event,
    clan_tag varchar(16) not null
        constraint maintenance_alert_clan_clan_tag_fk
            references clan,
    sent_at  timestamp   not null,
    constraint maintenance_alert_pk
        primary key (event_id, clan_tag)
);
