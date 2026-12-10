-- phpMyAdmin SQL Dump
-- version 5.2.0
-- https://www.phpmyadmin.net/
--
-- Хост: 127.0.0.1:3306
-- Время создания: Окт 03 2026 г., 11:54
-- Версия сервера: 8.0.30
-- Версия PHP: 7.2.34

SET SQL_MODE = "NO_AUTO_VALUE_ON_ZERO";
START TRANSACTION;
SET time_zone = "+00:00";


/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8mb4 */;

--
-- База данных: `komi`
--

-- --------------------------------------------------------

--
-- Структура таблицы `dish`
--

CREATE TABLE `dish` (
  `id` bigint NOT NULL,
  `name` varchar(150) COLLATE utf8mb4_unicode_ci NOT NULL,
  `category` varchar(80) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'суп / основное / выпечка / напиток / десерт',
  `national_cuisine` varchar(80) COLLATE utf8mb4_unicode_ci DEFAULT 'коми' COMMENT 'коми / русская / смешанная',
  `description` text COLLATE utf8mb4_unicode_ci,
  `is_traditional` tinyint(1) NOT NULL DEFAULT '1' COMMENT '1 = традиционное коми-блюдо',
  `establishment_id` bigint NOT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Блюда (гид по блюдам Коми)';

--
-- Дамп данных таблицы `dish`
--

INSERT INTO `dish` (`id`, `name`, `category`, `national_cuisine`, `description`, `is_traditional`, `establishment_id`, `created_at`) VALUES
(1, 'Шаньги с картофелем', 'выпечка', 'коми', 'Открытые пирожки с картофельной начинкой — классика коми-кухни', 1, 1, '2026-10-03 08:51:07'),
(2, 'Юрка (пельмени по-коми)', 'основное', 'коми', 'Пельмени с мясом лося или оленя, подаются со сметаной', 1, 1, '2026-10-03 08:51:07'),
(3, 'Уха из сига', 'суп', 'коми', 'Наваристая уха из сига с луком и зеленью', 1, 2, '2026-10-03 08:51:07'),
(4, 'Пирог с черникой', 'десерт', 'коми', 'Открытый пирог с лесной черникой', 1, 3, '2026-10-03 08:51:07'),
(5, 'Стейк из оленины', 'основное', 'коми', 'Мраморная оленина средней прожарки с брусничным соусом', 1, 2, '2026-10-03 08:51:07');

-- --------------------------------------------------------

--
-- Структура таблицы `establishment`
--

CREATE TABLE `establishment` (
  `id` bigint NOT NULL,
  `name` varchar(150) COLLATE utf8mb4_unicode_ci NOT NULL,
  `address` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `type` varchar(50) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'ресторан / кафе / столовая / этно-кафе',
  `phone` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `latitude` decimal(10,7) DEFAULT NULL COMMENT 'Широта (OSM / 2GIS)',
  `longitude` decimal(10,7) DEFAULT NULL COMMENT 'Долгота (OSM / 2GIS)',
  `osm_id` varchar(30) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'Идентификатор объекта в OpenStreetMap',
  `twogis_id` varchar(30) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'Идентификатор объекта в 2GIS',
  `description` text COLLATE utf8mb4_unicode_ci,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Заведения общественного питания Республики Коми (карта)';

--
-- Дамп данных таблицы `establishment`
--

INSERT INTO `establishment` (`id`, `name`, `address`, `type`, `phone`, `latitude`, `longitude`, `osm_id`, `twogis_id`, `description`, `created_at`, `updated_at`) VALUES
(1, 'Этно-кафе «Парма»', 'г. Сыктывкар, ул. Коммунистическая, 23', 'этно-кафе', '+7-8212-20-11-22', '61.6688000', '50.8356000', 'way/123456', '7000000101', 'Традиционная коми-кухня в центре города', '2026-10-03 08:51:06', NULL),
(2, 'Ресторан «Север»', 'г. Сыктывкар, ул. Ленина, 50', 'ресторан', '+7-8212-30-22-33', '61.6701000', '50.8402000', 'way/123457', '7000000102', 'Современная северная кухня', '2026-10-03 08:51:06', NULL),
(3, 'Кафе «Чудь»', 'г. Сыктывкар, пр. Октябрьский, 12', 'кафе', '+7-8212-40-33-44', '61.6655000', '50.8289000', 'node/98765', '7000000103', 'Уютное кафе с коми-пирогами', '2026-10-03 08:51:06', NULL),
(4, 'Столовая «Воркута»', 'г. Воркута, ул. Ленина, 8', 'столовая', '+7-82151-5-11-00', '67.4978000', '64.0525000', 'node/98766', '7000000104', 'Северные блюда и пельмени', '2026-10-03 08:51:06', NULL),
(5, 'Ресторан «Ижма»', 'г. Ухта, ул. Мира, 15', 'ресторан', '+7-8216-70-55-66', '63.5671000', '53.6930000', 'way/123458', '7000000105', 'Рыбные блюда и дичь', '2026-10-03 08:51:06', NULL);

-- --------------------------------------------------------

--
-- Структура таблицы `master_class`
--

CREATE TABLE `master_class` (
  `id` bigint NOT NULL,
  `name` varchar(200) COLLATE utf8mb4_unicode_ci NOT NULL,
  `event_datetime` datetime NOT NULL,
  `duration_minutes` int NOT NULL DEFAULT '90',
  `host` varchar(100) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'Ведущий',
  `youtube_url` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'Ссылка на видео (YouTube API)',
  `youtube_video_id` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'ID видео для YouTube API',
  `establishment_id` bigint NOT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
) ;

--
-- Дамп данных таблицы `master_class`
--

INSERT INTO `master_class` (`id`, `name`, `event_datetime`, `duration_minutes`, `host`, `youtube_url`, `youtube_video_id`, `establishment_id`, `created_at`) VALUES
(1, 'Печём шаньги по-коми', '2025-03-20 18:00:00', 120, 'Мария Иванова', 'https://youtube.com/watch?v=dQw4w9WgXcQ', 'dQw4w9WgXcQ', 1, '2026-10-03 08:51:07'),
(2, 'Юрка: секреты северных пельменей', '2025-04-12 17:30:00', 150, 'Иван Петров', 'https://youtube.com/watch?v=abc123def45', 'abc123def45', 1, '2026-10-03 08:51:07'),
(3, 'Уха из сига на костре', '2025-05-10 16:00:00', 90, 'Алексей Сидоров', 'https://youtube.com/watch?v=xyz789uvw12', 'xyz789uvw12', 2, '2026-10-03 08:51:07'),
(4, 'Пироги с лесными ягодами', '2025-06-05 15:00:00', 100, 'Ольга Козлова', 'https://youtube.com/watch?v=pqr456stu78', 'pqr456stu78', 3, '2026-10-03 08:51:07'),
(5, 'Стейк из оленины: правильная прожарка', '2025-07-01 19:00:00', 90, 'Сергей Морозов', 'https://youtube.com/watch?v=mno321jkl09', 'mno321jkl09', 2, '2026-10-03 08:51:07');

-- --------------------------------------------------------

--
-- Структура таблицы `master_class_recipe`
--

CREATE TABLE `master_class_recipe` (
  `id` bigint NOT NULL,
  `master_class_id` bigint NOT NULL,
  `recipe_id` bigint NOT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Связь мастер-классов и рецептов';

--
-- Дамп данных таблицы `master_class_recipe`
--

INSERT INTO `master_class_recipe` (`id`, `master_class_id`, `recipe_id`, `created_at`) VALUES
(1, 1, 1, '2026-10-03 08:51:07'),
(2, 2, 2, '2026-10-03 08:51:07'),
(3, 3, 3, '2026-10-03 08:51:07'),
(4, 4, 4, '2026-10-03 08:51:07'),
(5, 5, 5, '2026-10-03 08:51:07');

-- --------------------------------------------------------

--
-- Структура таблицы `recipe`
--

CREATE TABLE `recipe` (
  `id` bigint NOT NULL,
  `cooking_steps` text COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'Шаги приготовления',
  `difficulty` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'средняя',
  `cooking_time_min` int NOT NULL DEFAULT '30',
  `ingredients` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `dish_id` bigint DEFAULT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
) ;

--
-- Дамп данных таблицы `recipe`
--

INSERT INTO `recipe` (`id`, `cooking_steps`, `difficulty`, `cooking_time_min`, `ingredients`, `dish_id`, `created_at`) VALUES
(1, '1. Замесить тесто. 2. Отварить картофель, сделать пюре. 3. Сформировать шаньги. 4. Выпекать 20 мин при 200°C.', 'лёгкая', 60, 'мука, молоко, дрожжи, картофель, масло, соль', 1, '2026-10-03 08:51:07'),
(2, '1. Замесить крутое тесто. 2. Приготовить фарш из оленины с луком. 3. Слепить пельмени. 4. Варить 8–10 мин.', 'средняя', 90, 'мука, яйцо, оленина/лось, лук, соль, перец, сметана', 2, '2026-10-03 08:51:07'),
(3, '1. Сварить бульон из головы и костей сига. 2. Добавить филе, лук, перец. 3. Варить 15 мин. 4. Подать с зеленью.', 'лёгкая', 45, 'сиг 1 кг, лук, лавровый лист, перец, укроп, соль', 3, '2026-10-03 08:51:07'),
(4, '1. Замесить песочное тесто. 2. Выложить чернику с сахаром. 3. Выпекать 25 мин при 180°C.', 'лёгкая', 50, 'мука, масло, сахар, черника, яйцо', 4, '2026-10-03 08:51:07'),
(5, '1. Достать мясо заранее. 2. Посолить, поперчить. 3. Обжарить по 4 мин с каждой стороны. 4. Подать с брусничным соусом.', 'средняя', 30, 'оленина 300 г, соль, перец, масло, брусника, сахар', 5, '2026-10-03 08:51:07');

-- --------------------------------------------------------

--
-- Структура таблицы `review`
--

CREATE TABLE `review` (
  `id` bigint NOT NULL,
  `text` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `rating` tinyint NOT NULL,
  `review_date` date NOT NULL,
  `author` varchar(100) COLLATE utf8mb4_unicode_ci NOT NULL,
  `establishment_id` bigint NOT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
) ;

--
-- Дамп данных таблицы `review`
--

INSERT INTO `review` (`id`, `text`, `rating`, `review_date`, `author`, `establishment_id`, `created_at`) VALUES
(1, 'Шаньги просто объедение! Настоящий вкус Коми.', 5, '2024-08-12', 'Алина М.', 1, '2026-10-03 08:51:07'),
(2, 'Юрка с олениной — лучшее, что пробовал на Севере.', 5, '2024-09-01', 'Игорь С.', 1, '2026-10-03 08:51:07'),
(3, 'Уха ароматная, обслуживание на высоте.', 4, '2024-07-20', 'Мария К.', 2, '2026-10-03 08:51:07'),
(4, 'Пирог с черникой — как у бабушки. Обязательно вернусь!', 5, '2024-06-15', 'Дмитрий П.', 3, '2026-10-03 08:51:07'),
(5, 'Стейк из оленины превосходный, но цены кусаются.', 4, '2024-10-05', 'Елена В.', 2, '2026-10-03 08:51:07');

--
-- Индексы сохранённых таблиц
--

--
-- Индексы таблицы `dish`
--
ALTER TABLE `dish`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_dish_establishment` (`establishment_id`),
  ADD KEY `idx_dish_category` (`category`),
  ADD KEY `idx_dish_traditional` (`is_traditional`),
  ADD KEY `idx_dish_skunk_name` (`name`(50));

--
-- Индексы таблицы `establishment`
--
ALTER TABLE `establishment`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uniq_establishment_name` (`name`),
  ADD KEY `idx_establishment_type` (`type`),
  ADD KEY `idx_establishment_coords` (`latitude`,`longitude`),
  ADD KEY `idx_establishment_skunk_created` (`created_at`);

--
-- Индексы таблицы `master_class`
--
ALTER TABLE `master_class`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_master_class_establishment` (`establishment_id`),
  ADD KEY `idx_master_class_datetime` (`event_datetime`),
  ADD KEY `idx_master_class_skunk_host` (`host`(50));

--
-- Индексы таблицы `master_class_recipe`
--
ALTER TABLE `master_class_recipe`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uniq_mc_recipe` (`master_class_id`,`recipe_id`),
  ADD KEY `idx_mcr_master_class` (`master_class_id`),
  ADD KEY `idx_mcr_recipe` (`recipe_id`);

--
-- Индексы таблицы `recipe`
--
ALTER TABLE `recipe`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_recipe_dish` (`dish_id`),
  ADD KEY `idx_recipe_difficulty` (`difficulty`),
  ADD KEY `idx_recipe_skunk_time` (`cooking_time_min`);

--
-- Индексы таблицы `review`
--
ALTER TABLE `review`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_review_establishment` (`establishment_id`),
  ADD KEY `idx_review_rating` (`rating`),
  ADD KEY `idx_review_skunk_date` (`review_date`);

--
-- AUTO_INCREMENT для сохранённых таблиц
--

--
-- AUTO_INCREMENT для таблицы `dish`
--
ALTER TABLE `dish`
  MODIFY `id` bigint NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=6;

--
-- AUTO_INCREMENT для таблицы `establishment`
--
ALTER TABLE `establishment`
  MODIFY `id` bigint NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=6;

--
-- AUTO_INCREMENT для таблицы `master_class`
--
ALTER TABLE `master_class`
  MODIFY `id` bigint NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT для таблицы `master_class_recipe`
--
ALTER TABLE `master_class_recipe`
  MODIFY `id` bigint NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=6;

--
-- AUTO_INCREMENT для таблицы `recipe`
--
ALTER TABLE `recipe`
  MODIFY `id` bigint NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT для таблицы `review`
--
ALTER TABLE `review`
  MODIFY `id` bigint NOT NULL AUTO_INCREMENT;

--
-- Ограничения внешнего ключа сохраненных таблиц
--

--
-- Ограничения внешнего ключа таблицы `dish`
--
ALTER TABLE `dish`
  ADD CONSTRAINT `fk_dish_establishment` FOREIGN KEY (`establishment_id`) REFERENCES `establishment` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE;

--
-- Ограничения внешнего ключа таблицы `master_class`
--
ALTER TABLE `master_class`
  ADD CONSTRAINT `fk_master_class_establishment` FOREIGN KEY (`establishment_id`) REFERENCES `establishment` (`id`) ON DELETE RESTRICT ON UPDATE CASCADE;

--
-- Ограничения внешнего ключа таблицы `master_class_recipe`
--
ALTER TABLE `master_class_recipe`
  ADD CONSTRAINT `fk_mcr_master_class` FOREIGN KEY (`master_class_id`) REFERENCES `master_class` (`id`) ON DELETE CASCADE ON UPDATE CASCADE,
  ADD CONSTRAINT `fk_mcr_recipe` FOREIGN KEY (`recipe_id`) REFERENCES `recipe` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;

--
-- Ограничения внешнего ключа таблицы `recipe`
--
ALTER TABLE `recipe`
  ADD CONSTRAINT `fk_recipe_dish` FOREIGN KEY (`dish_id`) REFERENCES `dish` (`id`) ON DELETE SET NULL ON UPDATE CASCADE;

--
-- Ограничения внешнего ключа таблицы `review`
--
ALTER TABLE `review`
  ADD CONSTRAINT `fk_review_establishment` FOREIGN KEY (`establishment_id`) REFERENCES `establishment` (`id`) ON DELETE CASCADE ON UPDATE CASCADE;
COMMIT;

/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
