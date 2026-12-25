# 03. Где хранится состояние

Сначала определяем владельца факта. Показанное в поиске блюдо ещё не обещано клиенту. Сообщение об оплате ещё не меняет состав заказа. Назначение курьера не означает, что кухня начала готовить.

![Сущности и кардинальности](svg/03-data.svg)

## Записи и выборки

У каждого изменяемого объекта есть идентификатор, версия, время UTC и рынок. Город задаёт зону обслуживания и часовой пояс. Для заказа неизменяемы город, валюта и ресторан. Идентификатор содержит непрозрачный префикс маршрутизации, который сопоставляется с группой БД в серверном справочнике. Проверка доступа обязательна даже при известном ID.

| Владелец и таблицы | Поля и связи | Как читать или защищать |
|---|---|---|
| Профиль · customer, address | customer_id → много address_id, координаты, ориентир, язык, телефон по ссылке на защищённую запись | Выборка по владельцу. При оформлении сохраняем зашифрованный снимок адреса с отдельным сроком удаления |
| Каталог · restaurant, dish, availability | restaurant_id → много dish_id, city_id, кухня, геоточка, часы, рейтинг, min_minor. У блюда цена, валюта, аллергены, photo_key, menu_version. Наличие по паре restaurant_id, dish_id и revision | Фильтры и геовыборка из производного индекса. Точная проверка в локальной БД ресторана при создании |
| Цена · quote, quote_item | quote_id, customer_id, restaurant_id, items_hash, menu_version, условия скидки, снимок тарифа, expires_at | Уникальное использование quote_id при создании заказа, новая цена требует нового согласия |
| Заказ · orders, order_item | order_id, customer_id, restaurant_id, address_ref, quote_id, stage, version, replacement_policy, total_minor, currency, created_at. Строка (order_id, line_no), dish_id, название, qty, unit_minor, discount_minor, valid_from_version. Прежняя версия строки хранится в истории | Текущие по (restaurant_id, stage, created_at), история по (customer_id, created_at DESC, order_id), снимок названия и цены сохраняется при редактировании меню |
| Изменение · substitution | change_id, order_id, line_no, missing_qty, alternative, delta_minor, decision, expires_at, state, expected_version | Ограничение на одну открытую замену в заказе, частичный индекс по expires_at для таймера. Несколько недостач объединяем или обрабатываем последовательно |
| Деньги · payment_attempt, refund | attempt_id, order_id, purpose, change_id?, method, amount_minor, currency, provider_ref, status. Возврат refund_id, attempt_id, reason_id, amount_minor, status | Уникальны (provider, provider_ref) и (attempt_id, reason_id). Только одна неопределённая попытка на цель. Поиск зависших по (status, next_check_at) |
| Расчёты · journal, posting, payout | journal_id, business_key, валюта, строки с account_id и signed_minor. payout_id, beneficiary, period, amount_minor, status | Сумма проводок одного документа по валюте = 0. business_key уникален. Исправление обратной проводкой. Выплата с уникальным идентификатором ведомости |
| Лояльность · campaign, redemption, wallet, point_entry | campaign_id, customer_id, order_id, state, reserved, expires_at, лимиты. wallet_id, available, reserved, version | Уникальность однократного купона на клиента и отдельное ограничение на заказ. Реферал за первый оплаченный и вручённый заказ, уникальная пара участник и программа |
| Доставка · courier, offer, assignment | courier_id, vehicle, capacity, shift, rating. offer_id, order_id, courier_id, epoch, expires_at. assignment_id, order_id, courier_id, slot, state, picked_at | Одна активная связь на заказ и одна на (courier_id, slot). Индекс по активным заданиям курьера. История переназначений сохраняется |
| Присутствие · last_position | courier_id, session_id, seq, measured_at, received_at, lat, lon, accuracy | Точка и индекс близости восстанавливаются из свежих сигналов. Сырой GPS не попадает в историю заказов |
| Общение · review, chat_message, delivery_receipt | Отзыв на завершённый order_id от его владельца, адресат rating_target. Сообщение привязано к заказу, получателю, каналу и времени | Один отзыв на адресата в заказе. Доступ к чату ограничен участниками и временем, статистика ресторанов строится из событий |
| Надёжность · order_event, outbox, inbox, request_key | (order_id, version), actor, from_stage, to_stage, event_id, payload, trace_id. Отдельно next_try, published_at. Ключ входящего события (consumer, event_id) | Уникальный (actor, operation, path, key), хеш тела, id ресурса и исходный результат. Неизменяемый журнал переходов, повтор не создаёт вторую запись |

## Один заказ и четыре независимые оси

![Состояния заказа, оплаты и курьера](svg/04-states.svg)

| Ось | Допустимые значения | Ограничение |
|---|---|---|
| Этап заказа | PAYMENT_PENDING → WAIT_RESTAURANT → ACCEPTED → COOKING → READY → PICKED_UP → ARRIVED → DELIVERED. Для наличных возможен DELIVERED_DUE между ARRIVED и DELIVERED | Наличные начинают с WAIT_RESTAURANT. CANCELLED терминален. READY после изменения состава может вернуться к COOKING с записью причины |
| Платёж | CHECKING, DECLINED, PAID, CASH_DUE. Отдельные операции доплаты и REFUND_PENDING, REFUNDED с суммами | PARTIALLY_REFUNDED — расчётное представление общей суммы. Промежуточный статус не может затереть финальный |
| Назначение | SEARCHING → PLANNED → OFFERED → ASSIGNED → ON_ROUTE → RELEASED. Из первых четырёх возможен новый поиск с увеличением epoch | На CF-5 запускаем подбор, на CF-7 фиксируем согласие, на CF-9 открываем карту. До забора можно переназначать |
| Замена | Нет открытой → WAIT_DECISION / WAIT_TOPUP → APPLIED или REMOVED | Не затирает этап. При ожидании решения блокирует приготовление остальных блюд, выдачу и забор. Отмена допустима по сохранённому этапу |

### Минимальные гарантии записи

Одна локальная транзакция блокирует заказ, затем связанные записи в стабильном порядке. Проверяет полномочия, версию, допустимость перехода и отсутствие конфликтующих ожиданий. Фиксирует изменение, историю, результат повтора и outbox. Внешний HTTP-вызов выполняется после commit. Успех до commit не показываем.

```sql
CREATE UNIQUE INDEX one_active_order ON assignment(order_id)
  WHERE state IN ('PLANNED','OFFERED','ASSIGNED','ON_ROUTE');
CREATE UNIQUE INDEX one_active_slot ON assignment(courier_id, slot)
  WHERE state IN ('PLANNED','OFFERED','ASSIGNED','ON_ROUTE');
CREATE UNIQUE INDEX unique_effect ON journal(business_key);
CREATE UNIQUE INDEX one_version ON order_event(order_id, version);
CREATE UNIQUE INDEX unique_delivery ON inbox(consumer, event_id);
```

Пример гонки CF-6 и отмены. Обе команды прочитали ACCEPTED, v7. Первая обновляет строку с условием `version = 7 AND stage = 'ACCEPTED'`. Вторая не меняет строк, получает 409 с v8 и новым разрешённым действием. Если первой была отмена, освобождаются слот и резервы, инициируется возврат. Если первой была кухня, самообслуживание закрыто. Повтор **того же ключа с тем же телом** получает исходный результат до проверки устаревшей версии.

### Где заканчивается атомарность

На старте рынок — локальная группа PostgreSQL. Каталог, заказы, назначения и учёт денег разделены схемами и ролями. Команды переходов проходят через ядро. Платёжный адаптер передаёт проверенный результат в ограниченную команду ядра. Сетевой PSP, индекс поиска, кэш и мобильный клиент в транзакцию не входят.

При разделении рынка заказ, ресторан, его меню и назначения одной зоны переезжают вместе. Курьер обслуживает одну зону за смену, переносится после освобождения слотов. Кошелёк и общая квота кампании остаются у одного владельца по рынку. Если владелец уже на другом узле, операция проходит через резерв с ключом order_id, подтверждение и освобождение по таймеру после сверки. До успешного резерва не запрашиваем оплату. Для истории по нескольким зонам есть проекция по клиенту, сразу после изменения читаем заказ по ID с владельца.

Внутри группы журнал событий и архив делим по месяцу. Для уникальности версии при временном партиционировании используем отдельный реестр ключей без временного разбиения либо секционируем сам журнал по order_id. Приведённый индекс относится к неразделённой таблице или разбиению по order_id. Холодная история по ссылке, финансовые ключи и незаконченные операции не удаляются вместе с оперативным кэшем.
