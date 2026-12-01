"""Extracted Telegram handlers for staged NyaBot architecture.

The handlers keep their original function bodies. During migration, register(ctx)
receives the legacy newfile.py globals so business logic and shared state remain
unchanged.
"""

from __future__ import annotations


def _inject(ctx):
    for _name, _value in ctx.items():
        if _name not in {"__name__", "__package__", "__loader__", "__spec__", "__cached__", "__builtins__"}:
            globals()[_name] = _value


HANDLER_NAMES = ['cmd_xp_audit', 'cmd_global_stats', 'cmd_economy_stats', 'cmd_game_stats', 'cmd_bot_status', 'cmd_dashboard', 'admin_force_save_command', 'admin_give_gif_command', 'admin_give_stars_all_command', 'admin_give_command', 'dragon_audio_file_id']


def _audit_int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError, OverflowError):
        return 0


def cmd_xp_audit(message):
    """Owner-only inspection of profile XP and recent award provenance."""
    if not _is_owner_admin(message):
        return
    parts = (message.text or '').strip().split(maxsplit=1)
    target_id = None
    target_name = None
    if message.reply_to_message and (len(parts) < 2 or parts[1].lower() in ('reply', '.', '-', '@reply', 'this')):
        target = message.reply_to_message.from_user
        target_id = target.id
        target_name = target.username or target.first_name or f'ID:{target_id}'
    elif len(parts) >= 2:
        target_id, target_name = resolve_user_from_string(message.chat.id, parts[1])
    if not target_id:
        bot.reply_to(message, '❌ Формат: <code>/xpaudit @username</code> или ответом на сообщение.', parse_mode='HTML')
        return

    econ = get_user_econ(user_id=target_id, user_tag=target_name)
    try:
        xp = max(0, int(econ.get('account_exp', 0) or 0))
    except (TypeError, ValueError, OverflowError):
        xp = 0
    level, _, next_exp, bar = get_account_level(xp)
    level_100_exp = account_exp_for_level(100)
    msg_stats = econ.get('msg_stats', {}) if isinstance(econ.get('msg_stats'), dict) else {}
    achievements = econ.get('achievements', [])
    achievements_count = len(achievements) if isinstance(achievements, (list, tuple, set)) else 0
    games_played = max(0, _audit_int(econ.get('mini_games_played', 0)))
    game_wins = max(0, _audit_int(econ.get('mini_games_wins', 0)))
    messages = max(0, _audit_int(msg_stats.get('total_count', 0)))
    work_exp = max(0, _audit_int(econ.get('work_exp', 0)))
    stars_donated = max(0, _audit_int(econ.get('stars_donated', 0)))
    season_points = max(0, _audit_int(econ.get('season_points', 0)))
    text_lines = [
        '🔎 <b>АУДИТ ОПЫТА ПРОФИЛЯ</b>',
        '━━━━━━━━━━━━━━━━━━━━',
        f'👤 Игрок: <b>{html.escape(str(target_name or target_id))}</b> (<code>{int(target_id)}</code>)',
        f'⭐ Текущий уровень: <b>{level}</b>',
        f'📈 Всего EXP: <b>{xp:,}</b>',
        f'🧮 До следующего уровня: <b>{max(0, next_exp - xp):,}</b> EXP',
        f'🎯 Порог 100 уровня: <b>{level_100_exp:,}</b> EXP',
        f'📊 Прогресс: <code>{bar}</code>',
        '━━━━━━━━━━━━━━━━━━━━',
        '<b>Контекст аккаунта:</b>',
        f'💬 Сообщений: <b>{messages:,}</b> · 🎮 Мини-игр: <b>{games_played:,}</b> (побед: {game_wins:,})',
        f'🏆 Достижений: <b>{achievements_count}</b> · 💼 Опыт работы: <b>{work_exp:,}</b>',
        f'⭐ Сезонные очки: <b>{season_points:,}</b> · 💎 Stars в статистике: <b>{stars_donated:,}</b>',
        '━━━━━━━━━━━━━━━━━━━━',
        '<b>Последние начисления:</b>',
    ]
    history = econ.get('account_exp_history', [])
    history = history if isinstance(history, list) else []
    if not history:
        text_lines.append('Истории старых начислений нет. Источник прежнего EXP определить задним числом нельзя; новые награды будут записываться после обновления.')
    else:
        for entry in reversed(history[-8:]):
            if not isinstance(entry, dict):
                continue
            try:
                gained = int(entry.get('gained', 0) or 0)
                before = int(entry.get('before', 0) or 0)
                after = int(entry.get('after', 0) or 0)
                timestamp = time.strftime('%d.%m %H:%M', time.localtime(float(entry.get('time', 0) or 0)))
            except (TypeError, ValueError, OverflowError, OSError):
                timestamp, gained, before, after = '?', 0, 0, 0
            source = html.escape(str(entry.get('source', 'activity'))[:64])
            signed = f'{gained:+,}'
            text_lines.append(f'• <code>{timestamp}</code> <b>{signed}</b> EXP · {source} · {before:,} → {after:,}')
    bot.reply_to(message, '\n'.join(text_lines), parse_mode='HTML')


def cmd_global_stats(message):
    if not _owner_only(message): return
    total,users=_global_message_stats(); active=len(_bot_chat_items(True)); all_groups=len(db.get('bot_chats',{})); profiles=len(db.get('economy',{}))
    bot.reply_to(message,f"📊 <b>ОБЩАЯ СТАТИСТИКА БОТА</b>\n━━━━━━━━━━━━━━━━━━━━\n🟢 Активных групп: <b>{active}</b>\n📋 Сохранённых групп: <b>{all_groups}</b>\n👤 Профилей: <b>{profiles}</b>\n💬 Сообщений в учёте: <b>{total:,}</b>\n👥 Пользователей с активностью: <b>{users}</b>\n⏱ Аптайм: <b>{_fmt_duration(time.time()-BOT_STARTED_AT)}</b>",parse_mode='HTML')

def cmd_economy_stats(message):
    if not _owner_only(message): return
    total_coins=total_bank=total_stars=0
    for econ in db.get('economy',{}).values():
        if isinstance(econ,dict): total_coins+=int(econ.get('balance',0) or 0); total_bank+=int(econ.get('bank_deposit',0) or 0); total_stars+=int(econ.get('stars_donated',0) or 0)
    bot.reply_to(message,f'💰 <b>ЭКОНОМИКА БОТА</b>\n━━━━━━━━━━━━━━━━━━━━\n🪙 Монет на руках: <b>{total_coins:,}</b>\n🏦 Монет в банках: <b>{total_bank:,}</b>\n💎 Stars в статистике донатов: <b>{total_stars:,}</b>',parse_mode='HTML')

def cmd_game_stats(message):
    if not _owner_only(message): return
    totals={k:0 for k in ('games','wheel_spins','cases_opened','mines_wins','fish','hunt')}
    for econ in db.get('economy',{}).values():
        stats=econ.get('stats',{}) if isinstance(econ,dict) else {}
        if isinstance(stats,dict):
            for k in totals: totals[k]+=int(stats.get(k,0) or 0)
    bot.reply_to(message,f'🎮 <b>СТАТИСТИКА ИГР</b>\n━━━━━━━━━━━━━━━━━━━━\n🎲 Всего игр: <b>{totals["games"]:,}</b>\n🎡 Колесо: <b>{totals["wheel_spins"]:,}</b>\n📦 Кейсов: <b>{totals["cases_opened"]:,}</b>\n💣 Побед в сапёре: <b>{totals["mines_wins"]:,}</b>\n🎣 Рыбалка: <b>{totals["fish"]:,}</b>\n🏹 Охота: <b>{totals["hunt"]:,}</b>',parse_mode='HTML')

def cmd_bot_status(message):
    if not _owner_only(message): return
    bot_state='🟢 работает' if db.get('bot_active',True) else '🔴 спящий режим'; neon='🟢 подключена' if DATABASE_URL else '🟡 локальный fallback'
    bot.reply_to(message,f"🤖 <b>NYABOT STATUS</b>\n━━━━━━━━━━━━━━━━━━━━\n🤖 Состояние: <b>{bot_state}</b>\n💾 Neon: <b>{neon}</b>\n🏢 Активных групп: <b>{len(_bot_chat_items(True))}</b>\n💾 Несохранённых изменений: <b>{'да' if db_dirty else 'нет'}</b>\n⏱ Аптайм: <b>{_fmt_duration(time.time()-BOT_STARTED_AT)}</b>\n⚡ Версия: <b>v{BOT_VERSION}</b>",parse_mode='HTML')

def cmd_dashboard(message):
    if not _owner_only(message): return
    total,_=_global_message_stats(); active=len(_bot_chat_items(True)); all_groups=len(db.get('bot_chats',{}))
    bot.reply_to(message,f"📊 <b>ПАНЕЛЬ МОНИТОРИНГА</b>\n━━━━━━━━━━━━━━━━━━━━\n🟢 Групп сейчас: <b>{active}</b>\n📋 Записей групп: <b>{all_groups}</b>\n💬 Сообщений: <b>{total:,}</b>\n⏱ Аптайм: <b>{_fmt_duration(time.time()-BOT_STARTED_AT)}</b>\n\n📋 /groups — все группы\n📈 /activity — активность\n📊 /stats — статистика\n🟢 /status — состояние\n🔎 /findgroup ID — найти группу\n👤 /user ID — найти пользователя\n💰 /economystats — экономика\n🎮 /gamestats — игры\n🔎 /groupinfo — текущая группа",parse_mode='HTML')

def admin_force_save_command(message):
    """Owner-only: немедленно сохраняет актуальную базу в JSON + Neon и отправляет JSON-бэкап в DB_CHANNEL_ID."""
    if not _is_owner_admin(message):
        return
    try:
        save_data(send_backup=True)
        bot.reply_to(
            message,
            f"💾 <b>ПРИНУДИТЕЛЬНОЕ СОХРАНЕНИЕ ВЫПОЛНЕНО</b>\n"
            f"📄 <code>{html.escape(DATA_FILE)}</code>\n"
            f"☁️ Neon: {'сохранён' if DATABASE_URL else 'не настроен'}\n"
            f"📦 Telegram-бэкап: {'отправлен в DB_CHANNEL_ID' if DB_CHANNEL_ID else 'DB_CHANNEL_ID не задан'}",
            parse_mode='HTML'
        )
    except Exception as e:
        bot.reply_to(message, f"❌ <b>Ошибка принудительного сохранения:</b> <code>{html.escape(str(e))}</code>", parse_mode='HTML')

def admin_give_gif_command(message):
    if not _is_owner_admin(message):
        return
    parts = (message.text or '').strip().split()
    if len(parts) < 3:
        bot.reply_to(message, "❌ Формат: <code>/give_gif @username gulya</code>\n\nДоступные GIF: <code>gulya</code>, <code>sakura_gif</code>, <code>mogger</code>, <code>cat</code>.", parse_mode='HTML')
        return
    target_raw, gif_id = parts[1], parts[2].lower()
    if gif_id not in PROFILE_GIFS:
        bot.reply_to(message, "❌ Такой GIF не найден. Используй: <code>gulya</code>, <code>sakura_gif</code>, <code>mogger</code>, <code>cat</code>.", parse_mode='HTML')
        return
    if message.reply_to_message and target_raw.lower() in ('reply', '.', '-', '@reply', 'this'):
        target = message.reply_to_message.from_user
        target_id = target.id
        target_name = target.username or target.first_name or f'ID:{target_id}'
    else:
        target_id, target_name = resolve_user_from_string(message.chat.id, target_raw)
    if not target_id:
        bot.reply_to(message, "❌ Не удалось найти пользователя. Укажи @username, ID или используй ответ на сообщение.")
        return
    econ = get_user_econ(target_id, target_name)
    owned = econ.setdefault('profile_gifs', [])
    if gif_id not in owned:
        owned.append(gif_id)
    econ['profile_gif'] = gif_id
    mark_dirty()
    gif = PROFILE_GIFS[gif_id]
    bot.reply_to(message, f"✅ Выдан GIF <b>{html.escape(gif['name'])}</b> пользователю <b>{html.escape(str(target_name))}</b>.\n🎞 GIF сразу установлен в профиль.", parse_mode='HTML')

def admin_give_stars_all_command(message):
    """Owner-only: выдаёт пользователю все постоянные товары Stars-магазина."""
    if not _is_owner_admin(message):
        return
    raw = (message.text or '').strip()
    parts = raw.split()
    target_id = None
    target_name = None
    if message.reply_to_message and (len(parts) < 2 or parts[1].lower() in ('reply', '.', '-', '@reply', 'this')):
        target = message.reply_to_message.from_user
        target_id = target.id
        target_name = target.username or target.first_name or f'ID:{target_id}'
    elif len(parts) >= 2:
        target_id, target_name = resolve_user_from_string(message.chat.id, parts[1])
    if not target_id:
        bot.reply_to(message, '❌ Формат: <code>/give_stars_all @username</code> или ответом на сообщение.', parse_mode='HTML')
        return
    econ = get_user_econ(user_id=target_id, user_tag=target_name)
    _grant_all_donations(econ)
    mark_dirty()
    bot.reply_to(
        message,
        f'✅ <b>ВСЕ STARS-ТОВАРЫ ВЫДАНЫ</b>\n👤 {html.escape(str(target_name or target_id))}\n⭐️ Выданы VIP навсегда, все косметические товары, GIF, донатные машины и донатные бизнесы.',
        parse_mode='HTML'
    )



def _tg_bot_api_call(method, payload=None):
    """Direct Telegram Bot API call using stdlib urllib (no extra files needed)."""
    import json
    import urllib.error
    import urllib.request

    token = str(globals().get('BOT_TOKEN') or getattr(bot, 'token', '') or '').strip()
    if not token:
        raise RuntimeError("BOT_TOKEN is not configured")
    body = json.dumps(payload or {}, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode('utf-8')
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode('utf-8', errors='replace')
        raise RuntimeError(f"Telegram API HTTP {exc.code}: {raw[:400]}") from exc
    data = json.loads(raw)
    if not data.get('ok'):
        raise RuntimeError(f"Telegram API {method} failed: {data.get('description', 'unknown error')}")
    return data.get('result')


def _extract_gift_info(gift):
    if isinstance(gift, dict):
        gid = str(gift.get('id', '') or '')
        stars = int(gift.get('star_count', 0) or 0)
        sticker = gift.get('sticker') or {}
        emoji = str((sticker.get('emoji') if isinstance(sticker, dict) else '') or '')
        is_burned = bool(gift.get('is_burned', False))
        is_premium = bool(gift.get('is_premium', False))
        remaining = gift.get('remaining_count')
        personal_remaining = gift.get('personal_remaining_count')
    else:
        gid = str(getattr(gift, 'id', '') or '')
        stars = int(getattr(gift, 'star_count', 0) or 0)
        sticker = getattr(gift, 'sticker', None)
        emoji = str(getattr(sticker, 'emoji', '') or '')
        is_burned = bool(getattr(gift, 'is_burned', False))
        is_premium = bool(getattr(gift, 'is_premium', False))
        remaining = getattr(gift, 'remaining_count', None)
        personal_remaining = getattr(gift, 'personal_remaining_count', None)
    sold_out = (
        is_burned
        or is_premium
        or (remaining is not None and int(remaining) <= 0)
        or (personal_remaining is not None and int(personal_remaining) <= 0)
    )
    return {
        'id': gid,
        'stars': stars,
        'emoji': emoji or '🎁',
        'sold_out': sold_out,
    }


def _fetch_bot_star_balance():
    res = _tg_bot_api_call('getMyStarBalance', {})
    if isinstance(res, dict) and 'amount' in res:
        return int(res.get('amount') or 0)
    return None


def _fetch_available_gifts_normalized():
    gifts_raw = None
    if hasattr(bot, 'get_available_gifts'):
        result = bot.get_available_gifts()
        gifts_raw = getattr(result, 'gifts', None) if not isinstance(result, dict) else result.get('gifts')
    if gifts_raw is None:
        result = _tg_bot_api_call('getAvailableGifts', {})
        gifts_raw = result.get('gifts', []) if isinstance(result, dict) else []
    return [_extract_gift_info(g) for g in (gifts_raw or [])]


def _pick_ring_gift(gifts, explicit_gift_id=None, target_stars=100):
    active = [g for g in gifts if not g['sold_out'] and g['id']]
    if explicit_gift_id:
        for g in active:
            if g['id'] == str(explicit_gift_id):
                return g
        return None
    for g in active:
        if g['emoji'] == '💍' and g['stars'] == target_stars:
            return g
    for g in active:
        if '💍' in g['emoji']:
            return g
    for g in active:
        if g['stars'] == target_stars:
            return g
    return None


def admin_withdraw_gifts_command(message):
    """Owner-only: отправить подарки (по умолчанию 6 колец 💍 по 100 ⭐) с баланса бота владельцу."""
    if not _is_owner_admin(message):
        return

    parts = (message.text or '').strip().split()[1:]
    confirm = False
    count = 6
    explicit_gift_id = None
    target_id = int(ADMIN_ID)

    for arg in parts:
        low = arg.lower()
        if low in {'confirm', 'да', 'yes', 'send', 'отправить'}:
            confirm = True
        elif arg.isdigit() and len(arg) <= 3:
            count = max(1, min(100, int(arg)))
        elif arg.startswith('to=') and arg[3:].isdigit():
            target_id = int(arg[3:])
        elif arg.startswith('id='):
            explicit_gift_id = arg[3:].strip()
        elif arg.isdigit() and len(arg) >= 6:
            explicit_gift_id = arg

    try:
        balance = _fetch_bot_star_balance()
    except Exception as exc:
        balance = None
        balance_err = str(exc)
    else:
        balance_err = None

    try:
        gifts = _fetch_available_gifts_normalized()
    except Exception as exc:
        bot.reply_to(
            message,
            f"❌ <b>Не удалось получить список подарков Telegram:</b>\n<code>{html.escape(str(exc))}</code>",
            parse_mode='HTML',
        )
        return

    chosen = _pick_ring_gift(gifts, explicit_gift_id=explicit_gift_id, target_stars=100)
    if not chosen:
        sample = [f"{g['emoji']} {g['stars']}⭐ (<code>{html.escape(g['id'])}</code>)" for g in gifts if not g['sold_out']][:12]
        sample_text = "\n".join(sample) if sample else "нет доступных подарков"
        bot.reply_to(
            message,
            f"❌ <b>Подходящий подарок не найден.</b>\n\nДоступные подарки:\n{sample_text}\n\n"
            f"Укажи ID вручную: <code>/withdraw_gifts {count} id=&lt;gift_id&gt;</code>",
            parse_mode='HTML',
        )
        return

    unit_stars = chosen['stars']
    total_cost = unit_stars * count
    max_affordable = (balance // unit_stars) if (balance is not None and unit_stars > 0) else count

    if not confirm:
        balance_line = (
            f"⭐️ Баланс бота: <b>{balance:,} ⭐</b>"
            if balance is not None
            else f"⭐️ Баланс бота: <i>не удалось прочитать ({html.escape(balance_err or 'ошибка')})</i>"
        )
        other_100 = [
            f"{g['emoji']} {g['stars']}⭐ — <code>{html.escape(g['id'])}</code>"
            for g in gifts if not g['sold_out'] and g['stars'] == 100
        ]
        other_block = ""
        if other_100:
            other_block = "\n\n<b>Подарки за 100 ⭐:</b>\n" + "\n".join(other_100[:8])
        afford_note = ""
        if balance is not None and balance < total_cost:
            afford_note = f"\n⚠️ На балансе хватит максимум на <b>{max_affordable} шт.</b> ({max_affordable * unit_stars} ⭐)."

        cmd_args = f"{count}" + (f" id={chosen['id']}" if explicit_gift_id else "")
        bot.reply_to(
            message,
            f"🎁 <b>ПРЕДПРОСМОТР ВЫВОДА ПОДАРКАМИ</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"{balance_line}\n"
            f"👤 Получатель: <code>{target_id}</code>\n"
            f"💍 Подарок: <b>{html.escape(chosen['emoji'])}</b> (<code>{html.escape(chosen['id'])}</code>) — <b>{unit_stars} ⭐</b>\n"
            f"📦 Количество: <b>{count} шт.</b> (итого <b>{total_cost} ⭐</b>){afford_note}\n\n"
            f"⚠️ <i>Важно: по правилам Telegram Bot API подарки, отправленные ботом через sendGift, "
            f"нельзя конвертировать обратно в звёзды на личном аккаунте (они останутся подарками в профиле).</i>\n\n"
            f"Чтобы подтвердить и отправить, напиши:\n"
            f"<code>/withdraw_gifts {cmd_args} confirm</code>{other_block}",
            parse_mode='HTML',
        )
        return

    if balance is not None and balance < unit_stars:
        bot.reply_to(
            message,
            f"❌ Недостаточно звёзд на балансе бота: <b>{balance} ⭐</b>, нужно минимум <b>{unit_stars} ⭐</b>.",
            parse_mode='HTML',
        )
        return

    to_send = min(count, max_affordable) if balance is not None else count
    sent = 0
    error_text = None

    for idx in range(to_send):
        try:
            if hasattr(bot, 'send_gift'):
                ok = bot.send_gift(user_id=target_id, gift_id=chosen['id'])
                if not ok:
                    raise RuntimeError("bot.send_gift returned False")
            else:
                _tg_bot_api_call('sendGift', {'user_id': int(target_id), 'gift_id': str(chosen['id'])})
            sent += 1
            if idx + 1 < to_send:
                time.sleep(0.8)
        except Exception as exc:
            error_text = str(exc)
            break

    try:
        new_balance = _fetch_bot_star_balance()
    except Exception:
        new_balance = None

    lines = [
        f"{'✅' if sent == to_send and not error_text else '⚠️'} <b>РЕЗУЛЬТАТ ОТПРАВКИ ПОДАРКОВ</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"👤 Получатель: <code>{target_id}</code>",
        f"💍 Подарок: <b>{html.escape(chosen['emoji'])}</b> ({unit_stars} ⭐)",
        f"📦 Отправлено: <b>{sent}/{to_send}</b> (потрачено <b>{sent * unit_stars} ⭐</b>)",
    ]
    if new_balance is not None:
        lines.append(f"⭐️ Остаток баланса бота: <b>{new_balance:,} ⭐</b>")
    if error_text:
        lines.append(f"❌ Остановлено из-за ошибки: <code>{html.escape(error_text[:300])}</code>")
    bot.reply_to(message, "\n".join(lines), parse_mode='HTML')

def admin_give_command(message):
    _admin_grant(message)

def dragon_audio_file_id(message):
    try:
        if not message or not getattr(message, 'from_user', None):
            return
        if message.from_user.id != ADMIN_ID:
            return
        if getattr(message.chat, 'type', '') != 'private':
            return

        file_id = None
        file_name = ''
        if getattr(message, 'audio', None):
            file_id = message.audio.file_id
            file_name = getattr(message.audio, 'file_name', '') or 'audio'
        elif getattr(message, 'document', None):
            doc = message.document
            mime = (getattr(doc, 'mime_type', '') or '').lower()
            name = getattr(doc, 'file_name', '') or 'document'
            if not mime.startswith('audio/') and not name.lower().endswith(('.mp3', '.m4a', '.ogg', '.wav', '.aac', '.flac')):
                return
            file_id = doc.file_id
            file_name = name

        if not file_id:
            return

        bot.reply_to(
            message,
            f"🎵 <b>Аудио получено</b>\n"
            f"📄 {html.escape(str(file_name))}\n"
            f"🆔 <code>{html.escape(str(file_id))}</code>",
            parse_mode='HTML'
        )
    except Exception as e:
        print(f'[DRAGON AUDIO FILE_ID ERROR] {e}')

def register(ctx, only=None):
    """Register selected handlers from this feature module."""
    _inject(ctx)
    bot = ctx["bot"]
    wanted = set(only) if only is not None else set(HANDLER_NAMES)
    registered = []
    if "cmd_xp_audit" in wanted:
        _handler = cmd_xp_audit
        _handler = serialize_user_action(_handler)
        bot.message_handler(commands=['xpaudit', 'xp_audit', 'опытаудит'])(_handler)
        ctx["cmd_xp_audit"] = _handler
        globals()["cmd_xp_audit"] = _handler
        registered.append("cmd_xp_audit")
    if "cmd_global_stats" in wanted:
        _handler = cmd_global_stats
        _handler = serialize_user_action(_handler)
        bot.message_handler(commands=['stats', 'статистика'])(_handler)
        ctx["cmd_global_stats"] = _handler
        globals()["cmd_global_stats"] = _handler
        registered.append("cmd_global_stats")
    if "cmd_economy_stats" in wanted:
        _handler = cmd_economy_stats
        _handler = serialize_user_action(_handler)
        bot.message_handler(commands=['economystats', 'экономика'])(_handler)
        ctx["cmd_economy_stats"] = _handler
        globals()["cmd_economy_stats"] = _handler
        registered.append("cmd_economy_stats")
    if "cmd_game_stats" in wanted:
        _handler = cmd_game_stats
        _handler = serialize_user_action(_handler)
        bot.message_handler(commands=['gamestats', 'игрыстат'])(_handler)
        ctx["cmd_game_stats"] = _handler
        globals()["cmd_game_stats"] = _handler
        registered.append("cmd_game_stats")
    if "cmd_bot_status" in wanted:
        _handler = cmd_bot_status
        _handler = serialize_user_action(_handler)
        bot.message_handler(commands=['status', 'статус'])(_handler)
        ctx["cmd_bot_status"] = _handler
        globals()["cmd_bot_status"] = _handler
        registered.append("cmd_bot_status")
    if "cmd_dashboard" in wanted:
        _handler = cmd_dashboard
        _handler = serialize_user_action(_handler)
        bot.message_handler(commands=['dashboard', 'панель'])(_handler)
        ctx["cmd_dashboard"] = _handler
        globals()["cmd_dashboard"] = _handler
        registered.append("cmd_dashboard")
    if "admin_force_save_command" in wanted:
        _handler = admin_force_save_command
        _handler = serialize_user_action(_handler)
        bot.message_handler(commands=['save_json', 'force_save', 'сохранить', 'сохранить_json'])(_handler)
        ctx["admin_force_save_command"] = _handler
        globals()["admin_force_save_command"] = _handler
        registered.append("admin_force_save_command")
    if "admin_give_gif_command" in wanted:
        _handler = admin_give_gif_command
        _handler = serialize_user_action(_handler)
        bot.message_handler(commands=['give_gif', 'выдать_gif'])(_handler)
        ctx["admin_give_gif_command"] = _handler
        globals()["admin_give_gif_command"] = _handler
        registered.append("admin_give_gif_command")
    if "admin_give_stars_all_command" in wanted:
        _handler = admin_give_stars_all_command
        _handler = serialize_user_action(_handler)
        bot.message_handler(commands=['give_stars_all', 'выдать_все_звезды', 'stars_all'])(_handler)
        ctx["admin_give_stars_all_command"] = _handler
        globals()["admin_give_stars_all_command"] = _handler
        registered.append("admin_give_stars_all_command")
        if not ctx.get("_withdraw_gifts_registered"):
            _wg_handler = serialize_user_action(admin_withdraw_gifts_command)
            bot.message_handler(commands=['withdraw_gifts', 'вывести_подарки', 'send_rings'])(_wg_handler)
            ctx["admin_withdraw_gifts_command"] = _wg_handler
            ctx["_withdraw_gifts_registered"] = True
            globals()["admin_withdraw_gifts_command"] = _wg_handler
    if "admin_give_command" in wanted:
        _handler = admin_give_command
        _handler = serialize_user_action(_handler)
        bot.message_handler(commands=['give', 'выдать', 'grant'])(_handler)
        ctx["admin_give_command"] = _handler
        globals()["admin_give_command"] = _handler
        registered.append("admin_give_command")
    if "dragon_audio_file_id" in wanted:
        _handler = dragon_audio_file_id
        _handler = serialize_user_action(_handler)
        bot.message_handler(content_types=['audio', 'document'])(_handler)
        ctx["dragon_audio_file_id"] = _handler
        globals()["dragon_audio_file_id"] = _handler
        registered.append("dragon_audio_file_id")
    return registered
