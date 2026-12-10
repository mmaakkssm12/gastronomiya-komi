-- ============================================================
-- Гастрономия Коми — Полная схема БД под Рекомендуемый уровень
-- MySQL 8.0+ / OpenServer
-- ============================================================

SET NAMES utf8mb4;
SET time_zone = '+03:00';
SET FOREIGN_KEY_CHECKS = 0;

CREATE DATABASE IF NOT EXISTS `komi_gastronomiya`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `komi_gastronomiya`;

-- ------------------------------------------------------------
-- 1. Роли и пользователи (RBAC)
-- ------------------------------------------------------------
CREATE TABLE `role` (
  `id`            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `code`          VARCHAR(30)  NOT NULL COMMENT 'guest, user, operator, manager, admin',
  `name`          VARCHAR(50)  NOT NULL,
  `description`   VARCHAR(255) DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_role_code` (`code`)
) ENGINE=InnoDB;

INSERT INTO `role` (`code`, `name`, `description`) VALUES
('guest',    'Гость',         'Только просмотр'),
('user',     'Пользователь',  'Просмотр + отзывы'),
('operator', 'Оператор',      'CRUD основных сущностей'),
('manager',  'Менеджер',      'CRUD + импорт/экспорт + модерация'),
('admin',    'Администратор', 'Полный доступ');

CREATE TABLE `user` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `login`           VARCHAR(50)  NOT NULL,
  `email`           VARCHAR(120) DEFAULT NULL,
  `password_hash`   VARCHAR(255) NOT NULL,
  `full_name`       VARCHAR(120) DEFAULT NULL,
  `role_id`         INT UNSIGNED NOT NULL DEFAULT 2,
  `is_active`       TINYINT(1)   NOT NULL DEFAULT 1,
  `is_blocked`      TINYINT(1)   NOT NULL DEFAULT 0,
  `last_login_at`   DATETIME     DEFAULT NULL,
  `created_at`      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`      TIMESTAMP    NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  `deleted_at`      TIMESTAMP    NULL DEFAULT NULL COMMENT 'Мягкое удаление',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_user_login` (`login`),
  UNIQUE KEY `uk_user_email` (`email`),
  KEY `idx_user_role` (`role_id`),
  KEY `idx_user_active` (`is_active`, `is_blocked`),
  CONSTRAINT `fk_user_role` FOREIGN KEY (`role_id`) REFERENCES `role` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB;

-- admin / admin123  (пароль будет перехеширован при первом запуске)
INSERT INTO `user` (`login`, `email`, `password_hash`, `full_name`, `role_id`) VALUES
('admin', 'admin@komi.local', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.8KzqKzqKq', 'Администратор системы', 5),
('operator', 'operator@komi.local', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.8KzqKzqKq', 'Оператор', 3),
('user1', 'user@komi.local', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.8KzqKzqKq', 'Иван Пользователь', 2);

-- ------------------------------------------------------------
-- 2. Заведения
-- ------------------------------------------------------------
CREATE TABLE `establishment` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `name`            VARCHAR(150) NOT NULL,
  `address`         VARCHAR(255) NOT NULL,
  `type`            VARCHAR(50)  NOT NULL COMMENT 'ресторан / кафе / столовая / этно-кафе',
  `phone`           VARCHAR(30)  DEFAULT NULL,
  `latitude`        DECIMAL(10,7) DEFAULT NULL,
  `longitude`       DECIMAL(10,7) DEFAULT NULL,
  `osm_id`          VARCHAR(40)  DEFAULT NULL,
  `twogis_id`       VARCHAR(40)  DEFAULT NULL,
  `description`     TEXT,
  `status`          ENUM('draft','published','archived') NOT NULL DEFAULT 'published',
  `created_by`      BIGINT UNSIGNED DEFAULT NULL,
  `created_at`      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`      TIMESTAMP NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  `deleted_at`      TIMESTAMP NULL DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_est_type` (`type`),
  KEY `idx_est_status` (`status`),
  KEY `idx_est_coords` (`latitude`, `longitude`),
  KEY `idx_est_deleted` (`deleted_at`),
  CONSTRAINT `fk_est_created_by` FOREIGN KEY (`created_by`) REFERENCES `user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB;

INSERT INTO `establishment` (`name`, `address`, `type`, `phone`, `latitude`, `longitude`, `osm_id`, `twogis_id`, `description`, `status`) VALUES
('Этно-кафе «Парма»', 'г. Сыктывкар, ул. Коммунистическая, 23', 'этно-кафе', '+7-8212-20-11-22', 61.6688000, 50.8356000, 'way/123456', '7000000101', 'Традиционная коми-кухня в центре города', 'published'),
('Ресторан «Север»', 'г. Сыктывкар, ул. Ленина, 50', 'ресторан', '+7-8212-30-22-33', 61.6701000, 50.8402000, 'way/123457', '7000000102', 'Современная северная кухня', 'published'),
('Кафе «Чудь»', 'г. Сыктывкар, пр. Октябрьский, 12', 'кафе', '+7-8212-40-33-44', 61.6655000, 50.8289000, 'node/98765', '7000000103', 'Уютное кафе с коми-пирогами', 'published'),
('Столовая «Воркута»', 'г. Воркута, ул. Ленина, 8', 'столовая', '+7-82151-5-11-00', 67.4978000, 64.0525000, 'node/98766', '7000000104', 'Северные блюда и пельмени', 'published'),
('Ресторан «Ижма»', 'г. Ухта, ул. Мира, 15', 'ресторан', '+7-8216-70-55-66', 63.5671000, 53.6930000, 'way/123458', '7000000105', 'Рыбные блюда и дичь', 'published');

-- ------------------------------------------------------------
-- 3. Блюда
-- ------------------------------------------------------------
CREATE TABLE `dish` (
  `id`                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `name`                VARCHAR(150) NOT NULL,
  `category`            VARCHAR(80)  NOT NULL COMMENT 'суп / основное / выпечка / напиток / десерт',
  `national_cuisine`    VARCHAR(80)  DEFAULT 'коми',
  `description`         TEXT,
  `is_traditional`      TINYINT(1) NOT NULL DEFAULT 1,
  `establishment_id`    BIGINT UNSIGNED NOT NULL,
  `status`              ENUM('draft','published','archived') NOT NULL DEFAULT 'published',
  `created_by`          BIGINT UNSIGNED DEFAULT NULL,
  `created_at`          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`          TIMESTAMP NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  `deleted_at`          TIMESTAMP NULL DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_dish_est` (`establishment_id`),
  KEY `idx_dish_category` (`category`),
  KEY `idx_dish_status` (`status`),
  KEY `idx_dish_deleted` (`deleted_at`),
  CONSTRAINT `fk_dish_establishment` FOREIGN KEY (`establishment_id`) REFERENCES `establishment` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_dish_created_by` FOREIGN KEY (`created_by`) REFERENCES `user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB;

INSERT INTO `dish` (`name`, `category`, `national_cuisine`, `description`, `is_traditional`, `establishment_id`) VALUES
('Шаньги с картофелем', 'выпечка', 'коми', 'Открытые пирожки с картофельной начинкой — классика коми-кухни', 1, 1),
('Юрка (пельмени по-коми)', 'основное', 'коми', 'Пельмени с мясом лося или оленя, подаются со сметаной', 1, 1),
('Уха из сига', 'суп', 'коми', 'Наваристая уха из сига с луком и зеленью', 1, 2),
('Пирог с черникой', 'десерт', 'коми', 'Открытый пирог с лесной черникой', 1, 3),
('Стейк из оленины', 'основное', 'коми', 'Мраморная оленина средней прожарки с брусничным соусом', 1, 2);

-- ------------------------------------------------------------
-- 4. Рецепты
-- ------------------------------------------------------------
CREATE TABLE `recipe` (
  `id`                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `dish_id`             BIGINT UNSIGNED NOT NULL,
  `cooking_steps`       TEXT NOT NULL,
  `difficulty`          ENUM('лёгкая','средняя','сложная') NOT NULL DEFAULT 'средняя',
  `cooking_time_min`    INT UNSIGNED NOT NULL DEFAULT 60,
  `ingredients`         TEXT,
  `created_by`          BIGINT UNSIGNED DEFAULT NULL,
  `created_at`          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`          TIMESTAMP NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  `deleted_at`          TIMESTAMP NULL DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_recipe_dish` (`dish_id`),
  CONSTRAINT `fk_recipe_dish` FOREIGN KEY (`dish_id`) REFERENCES `dish` (`id`) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_recipe_created_by` FOREIGN KEY (`created_by`) REFERENCES `user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB;

INSERT INTO `recipe` (`dish_id`, `cooking_steps`, `difficulty`, `cooking_time_min`, `ingredients`) VALUES
(1, '1. Замесить тесто. 2. Отварить картофель, сделать пюре. 3. Сформировать шаньги. 4. Выпекать 20 мин при 200°C.', 'лёгкая', 60, 'мука, молоко, дрожжи, картофель, масло, соль'),
(2, '1. Замесить крутое тесто. 2. Приготовить фарш из оленины с луком. 3. Слепить пельмени. 4. Варить 8–10 мин.', 'средняя', 90, 'мука, яйцо, оленина/лось, лук, соль, перец, сметана'),
(3, '1. Сварить бульон из головы и костей сига. 2. Добавить филе, лук, перец. 3. Варить 15 мин. 4. Подать с зеленью.', 'лёгкая', 45, 'сиг 1 кг, лук, лавровый лист, перец, укроп, соль'),
(4, '1. Замесить песочное тесто. 2. Выложить чернику с сахаром. 3. Выпекать 25 мин при 180°C.', 'лёгкая', 50, 'мука, масло, сахар, черника, яйцо'),
(5, '1. Достать мясо заранее. 2. Посолить, поперчить. 3. Обжарить по 4 мин с каждой стороны. 4. Подать с брусничным соусом.', 'средняя', 30, 'оленина 300 г, соль, перец, масло, брусника, сахар');

-- ------------------------------------------------------------
-- 5. Мастер-классы
-- ------------------------------------------------------------
CREATE TABLE `master_class` (
  `id`                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `name`                VARCHAR(200) NOT NULL,
  `event_datetime`      DATETIME NOT NULL,
  `duration_minutes`    INT UNSIGNED NOT NULL DEFAULT 90,
  `host`                VARCHAR(100) NOT NULL,
  `youtube_url`         VARCHAR(255) DEFAULT NULL,
  `youtube_video_id`    VARCHAR(20)  DEFAULT NULL,
  `establishment_id`    BIGINT UNSIGNED NOT NULL,
  `status`              ENUM('new','in_progress','completed','cancelled') NOT NULL DEFAULT 'new',
  `created_by`          BIGINT UNSIGNED DEFAULT NULL,
  `created_at`          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`          TIMESTAMP NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  `deleted_at`          TIMESTAMP NULL DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_mc_est` (`establishment_id`),
  KEY `idx_mc_status` (`status`),
  KEY `idx_mc_datetime` (`event_datetime`),
  CONSTRAINT `fk_mc_establishment` FOREIGN KEY (`establishment_id`) REFERENCES `establishment` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_mc_created_by` FOREIGN KEY (`created_by`) REFERENCES `user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB;

INSERT INTO `master_class` (`name`, `event_datetime`, `duration_minutes`, `host`, `youtube_url`, `youtube_video_id`, `establishment_id`, `status`) VALUES
('Мастер-класс по шаням', '2026-12-15 15:00:00', 120, 'Мария Иванова', 'https://youtube.com/watch?v=dQw4w9WgXcQ', 'dQw4w9WgXcQ', 1, 'new'),
('Готовим юрку вместе', '2026-12-20 18:00:00', 90, 'Пётр Сидоров', NULL, NULL, 1, 'new');

-- ------------------------------------------------------------
-- 6. Связь мастер-класс ↔ рецепт (M:N)
-- ------------------------------------------------------------
CREATE TABLE `master_class_recipe` (
  `id`                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `master_class_id`   BIGINT UNSIGNED NOT NULL,
  `recipe_id`         BIGINT UNSIGNED NOT NULL,
  `created_at`        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_mcr` (`master_class_id`, `recipe_id`),
  CONSTRAINT `fk_mcr_mc` FOREIGN KEY (`master_class_id`) REFERENCES `master_class` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_mcr_recipe` FOREIGN KEY (`recipe_id`) REFERENCES `recipe` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB;

INSERT INTO `master_class_recipe` (`master_class_id`, `recipe_id`) VALUES (1, 1), (2, 2);

-- ------------------------------------------------------------
-- 7. Отзывы
-- ------------------------------------------------------------
CREATE TABLE `review` (
  `id`                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `text`                TEXT NOT NULL,
  `rating`              TINYINT NOT NULL CHECK (`rating` BETWEEN 1 AND 5),
  `review_date`         DATE NOT NULL,
  `author_name`         VARCHAR(100) NOT NULL,
  `user_id`             BIGINT UNSIGNED DEFAULT NULL,
  `establishment_id`    BIGINT UNSIGNED NOT NULL,
  `status`              ENUM('pending','approved','rejected') NOT NULL DEFAULT 'pending',
  `created_at`          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`          TIMESTAMP NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  `deleted_at`          TIMESTAMP NULL DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_review_est` (`establishment_id`),
  KEY `idx_review_user` (`user_id`),
  KEY `idx_review_status` (`status`),
  CONSTRAINT `fk_review_est` FOREIGN KEY (`establishment_id`) REFERENCES `establishment` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_review_user` FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB;

INSERT INTO `review` (`text`, `rating`, `review_date`, `author_name`, `establishment_id`, `status`) VALUES
('Шаньги просто объедение! Настоящий вкус Коми.', 5, '2024-08-12', 'Алина М.', 1, 'approved'),
('Юрка с олениной — лучшее, что пробовал на Севере.', 5, '2024-09-01', 'Игорь С.', 1, 'approved'),
('Уха ароматная, обслуживание на высоте.', 4, '2024-07-20', 'Мария К.', 2, 'approved'),
('Пирог с черникой — как у бабушки.', 5, '2024-06-15', 'Дмитрий П.', 3, 'approved'),
('Стейк из оленины превосходный, но цены кусаются.', 4, '2024-10-05', 'Елена В.', 2, 'approved');

-- ------------------------------------------------------------
-- 8. Кеш внешних API
-- ------------------------------------------------------------
CREATE TABLE `api_cache` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `provider`        VARCHAR(30)  NOT NULL COMMENT '2gis, osm, youtube',
  `cache_key`       VARCHAR(255) NOT NULL,
  `response_json`   JSON         NOT NULL,
  `http_status`     SMALLINT     DEFAULT 200,
  `fetched_at`      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `expires_at`      TIMESTAMP    NOT NULL,
  `hit_count`       INT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_cache` (`provider`, `cache_key`),
  KEY `idx_cache_expires` (`expires_at`)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 9. Журнал аудита
-- ------------------------------------------------------------
CREATE TABLE `audit_log` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id`         BIGINT UNSIGNED DEFAULT NULL,
  `action`          VARCHAR(50)  NOT NULL COMMENT 'login, create, update, delete, import, export, sync...',
  `entity_type`     VARCHAR(50)  DEFAULT NULL,
  `entity_id`       BIGINT UNSIGNED DEFAULT NULL,
  `old_values`      JSON DEFAULT NULL,
  `new_values`      JSON DEFAULT NULL,
  `ip_address`      VARCHAR(45)  DEFAULT NULL,
  `user_agent`      VARCHAR(255) DEFAULT NULL,
  `created_at`      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_audit_user` (`user_id`),
  KEY `idx_audit_action` (`action`),
  KEY `idx_audit_entity` (`entity_type`, `entity_id`),
  KEY `idx_audit_created` (`created_at`),
  CONSTRAINT `fk_audit_user` FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 10. Настройки приложения
-- ------------------------------------------------------------
CREATE TABLE `app_setting` (
  `id`          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `key`         VARCHAR(100) NOT NULL,
  `value`       TEXT,
  `description` VARCHAR(255) DEFAULT NULL,
  `updated_at`  TIMESTAMP NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_setting_key` (`key`)
) ENGINE=InnoDB;

INSERT INTO `app_setting` (`key`, `value`, `description`) VALUES
('cache_ttl_seconds', '3600', 'TTL кеша API в секундах'),
('default_language', 'ru', 'Язык интерфейса по умолчанию'),
('items_per_page', '25', 'Количество записей на странице'),
('enable_offline_queue', '1', 'Включить очередь офлайн-изменений');

-- ------------------------------------------------------------
-- 11. Очередь офлайн-изменений (синхронизация)
-- ------------------------------------------------------------
CREATE TABLE `sync_queue` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id`         BIGINT UNSIGNED DEFAULT NULL,
  `operation`       ENUM('create','update','delete') NOT NULL,
  `entity_type`     VARCHAR(50) NOT NULL,
  `entity_id`       BIGINT UNSIGNED DEFAULT NULL,
  `payload`         JSON NOT NULL,
  `status`          ENUM('pending','processing','done','error','conflict') NOT NULL DEFAULT 'pending',
  `error_message`   TEXT DEFAULT NULL,
  `created_at`      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `processed_at`    TIMESTAMP NULL DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_sync_status` (`status`),
  KEY `idx_sync_user` (`user_id`)
) ENGINE=InnoDB;

SET FOREIGN_KEY_CHECKS = 1;

-- Готово. Всего 11 таблиц + связи 1:N и M:N.