from contextlib import suppress
from dataclasses import dataclass
from enum import auto, IntEnum
from typing import Optional

from aiogram import Router
from aiogram.enums import ParseMode, ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, Message, InlineKeyboardButton, InlineKeyboardMarkup
from magic_filter import F

from database_manager import DatabaseManager
from entities import WarMember, ClanWarLeagueClan, ClanWarLeagueMember

router = Router()

CWL_PAGE_SIZE = 10


class CWLMapSide(IntEnum):
    clan = auto()
    opponent = auto()


class CWLAttacksSide(IntEnum):
    clan = auto()
    opponent = auto()


class CWLListOrder(IntEnum):
    by_trophies = auto()
    by_town_hall_and_heroes = auto()


class OutputView(IntEnum):
    cwl_info_day = auto()
    cwl_info_all_days = auto()
    cwl_attacks_day = auto()
    cwl_attacks_all_days = auto()
    cwl_map_day = auto()
    cwl_map_all_days = auto()
    cwl_skips_day = auto()
    cwl_skips_all_days = auto()
    cwl_list = auto()
    cwl_clans = auto()
    cwl_rating_list = auto()
    cwl_rating_choose = auto()
    cwl_rating_details = auto()
    cwl_rating_rules = auto()
    cwl_info_all_seasons = auto()
    cwl_map_all_seasons = auto()
    cwl_attacks_all_seasons = auto()
    cwl_skips_all_seasons = auto()
    cwl_rating_all_seasons = auto()
    cwl_clans_all_seasons = auto()


class CWLCallbackFactory(CallbackData, prefix='cwl'):
    output_view: OutputView
    update: bool = False
    show_opponent_info: Optional[bool] = None
    cwl_day: Optional[int] = None
    cwl_map_side: Optional[CWLMapSide] = None
    cwl_attacks_side: Optional[CWLAttacksSide] = None
    player_tag: Optional[str] = None
    cwl_list_order: Optional[CWLListOrder] = None
    show_skips: Optional[bool] = None
    count_bonus_points: Optional[bool] = None
    cwl_season: Optional[str] = None
    page: Optional[int] = None


def is_double_cwl_month(season: str, seasons: list[str]) -> bool:
    return sum(1 for s in seasons if s[:7] == season[:7]) >= 2


async def resolve_cwl_season(
        dm: DatabaseManager, callback_data: Optional[CWLCallbackFactory]
) -> tuple[Optional[str], list[str], Optional[str]]:
    seasons = await dm.load_clan_war_league_seasons()
    selected_season = callback_data.cwl_season if callback_data is not None else None
    if selected_season is not None:
        return selected_season, seasons, selected_season
    return (seasons[-1] if seasons else None), seasons, None


async def load_cwl_day_and_wars(
        dm: DatabaseManager, cwl_season: Optional[str], requested_day: Optional[int]
) -> tuple[Optional[int], Optional[dict], list[dict]]:
    if cwl_season is None:
        return None, None, []
    cwl_wars = await dm.load_clan_war_league_own_wars(cwl_season) or []
    if not cwl_wars:
        return None, None, []
    if requested_day is not None and 0 <= requested_day < len(cwl_wars):
        return requested_day, cwl_wars[requested_day], cwl_wars
    for state in ['inWar', 'preparation', 'warEnded']:
        for day in range(len(cwl_wars) - 1, -1, -1):
            if dm.of.state(cwl_wars[day]) == state:
                return day, cwl_wars[day], cwl_wars
    return 0, cwl_wars[0], cwl_wars


def build_cwl_season_nav_row(
        dm: DatabaseManager,
        target_view: OutputView,
        all_seasons_view: OutputView,
        cwl_season: Optional[str],
        seasons: list[str],
        selected_season: Optional[str],
        back_cwl_day: Optional[int] = None,
        **cb_kwargs
) -> list[InlineKeyboardButton]:
    if not seasons:
        return []
    nav_row = []
    season_index = seasons.index(cwl_season) if cwl_season in seasons else None
    if season_index is not None and season_index > 0:
        prev_season = seasons[season_index - 1]
        nav_row.append(InlineKeyboardButton(
            text=f'⬅️ {dm.of.short_season(prev_season, is_double_cwl_month(prev_season, seasons))}',
            callback_data=CWLCallbackFactory(
                output_view=target_view,
                cwl_season=prev_season,
                **cb_kwargs
            ).pack()
        ))
    if season_index is not None and season_index < len(seasons) - 1:
        next_season = seasons[season_index + 1]
        nav_row.append(InlineKeyboardButton(
            text=f'➡️ {dm.of.short_season(next_season, is_double_cwl_month(next_season, seasons))}',
            callback_data=CWLCallbackFactory(
                output_view=target_view,
                cwl_season=next_season,
                **cb_kwargs
            ).pack()
        ))
    nav_row.append(InlineKeyboardButton(
        text='🧾 Все сезоны',
        callback_data=CWLCallbackFactory(
            output_view=all_seasons_view,
            cwl_season=selected_season,
            cwl_day=back_cwl_day,
            **cb_kwargs
        ).pack()
    ))
    return nav_row


async def cwl_info(
        dm: DatabaseManager, callback_data: Optional[CWLCallbackFactory]
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    cwl_season, seasons, selected_season = await resolve_cwl_season(dm, callback_data)
    requested_day = callback_data.cwl_day if callback_data is not None else None
    cwl_day, cwlw, cwl_wars = await load_cwl_day_and_wars(dm, cwl_season, requested_day)
    if callback_data is not None and callback_data.show_opponent_info is not None:
        show_opponent_info = callback_data.show_opponent_info
    else:
        show_opponent_info = False
    text = (
        f'<b>⚔️ Информация об ЛВК</b>\n'
        f'\n'
    )
    button_upper_row = []
    button_lower_row = []
    if show_opponent_info:
        opponent_info_button = InlineKeyboardButton(
            text='🔼 Свернуть',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_info_day, show_opponent_info=False,
                cwl_day=cwl_day, cwl_season=selected_season
            ).pack()
        )
    else:
        opponent_info_button = InlineKeyboardButton(
            text='🔽 Развернуть',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_info_day, show_opponent_info=True,
                cwl_day=cwl_day, cwl_season=selected_season
            ).pack()
        )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_info_day, update=True, show_opponent_info=show_opponent_info,
            cwl_day=cwl_day, cwl_season=selected_season
        ).pack()
    )
    show_half = is_double_cwl_month(cwl_season, seasons) if cwl_season is not None else False
    if dm.of.state(cwlw) in ['preparation']:
        war_win_streak = await dm.load_war_win_streak(cwlw['opponent']['tag'])
        cw_log = await dm.load_clan_war_log(cwlw['opponent']['tag'])
        text += dm.of.cwlw_preparation(cwlw, cwl_season, show_half, cwl_day, show_opponent_info, war_win_streak, cw_log)
        button_upper_row.append(opponent_info_button)
        button_upper_row.append(update_button)
    elif dm.of.state(cwlw) in ['inWar', 'warEnded']:
        war_win_streak = await dm.load_war_win_streak(cwlw['opponent']['tag'])
        cw_log = await dm.load_clan_war_log(cwlw['opponent']['tag'])
        text += dm.of.cwlw_in_war_or_war_ended(cwlw, cwl_season, show_half, cwl_day, show_opponent_info, war_win_streak, cw_log)
        button_upper_row.append(opponent_info_button)
        button_upper_row.append(update_button)
    else:
        text += f'Информация об ЛВК отсутствует\n'
        button_upper_row.append(update_button)
    if cwlw is not None:
        previous_cwl_day_button = InlineKeyboardButton(
            text=f'⬅️ День {cwl_day}',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_info_day, show_opponent_info=show_opponent_info,
                cwl_day=cwl_day - 1, cwl_season=selected_season
            ).pack()
        )
        next_cwl_day_button = InlineKeyboardButton(
            text=f'➡️ День {cwl_day + 2}',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_info_day, show_opponent_info=show_opponent_info,
                cwl_day=cwl_day + 1, cwl_season=selected_season
            ).pack()
        )
        all_cwl_days_button = InlineKeyboardButton(
            text='🧾 Все дни',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_info_all_days, show_opponent_info=show_opponent_info,
                cwl_season=selected_season
            ).pack()
        )
        if cwl_day > 0:
            button_lower_row.append(previous_cwl_day_button)
        if cwl_day < len(cwl_wars) - 1:
            button_lower_row.append(next_cwl_day_button)
        button_lower_row.append(all_cwl_days_button)
    season_nav_row = build_cwl_season_nav_row(
        dm, OutputView.cwl_info_day, OutputView.cwl_info_all_seasons,
        cwl_season, seasons, selected_season, back_cwl_day=cwl_day,
        show_opponent_info=show_opponent_info
    )
    button_rows = []
    if len(button_upper_row) > 0:
        button_rows.append(button_upper_row)
    if len(button_lower_row) > 0:
        button_rows.append(button_lower_row)
    if len(season_nav_row) > 0:
        button_rows.append(season_nav_row)
    if len(button_rows) > 0:
        keyboard = InlineKeyboardMarkup(inline_keyboard=button_rows)
    else:
        keyboard = None
    return text, ParseMode.HTML, keyboard


async def cwl_map(
        dm: DatabaseManager, callback_data: Optional[CWLCallbackFactory], chat_id: int
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    cwl_season, seasons, selected_season = await resolve_cwl_season(dm, callback_data)
    requested_day = callback_data.cwl_day if callback_data is not None else None
    cwl_day, cwlw, cwl_wars = await load_cwl_day_and_wars(dm, cwl_season, requested_day)
    if callback_data is not None and callback_data.cwl_map_side is not None:
        cwl_map_side = callback_data.cwl_map_side
    else:
        cwl_map_side = CWLMapSide.opponent
    if callback_data is not None and callback_data.show_skips is not None:
        show_skips = callback_data.show_skips
    else:
        show_skips = False
    text = (
        f'<b>🗺️ Карта ЛВК</b>\n'
        f'\n'
    )
    button_upper_row = []
    button_lower_row = []
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_map_day, update=True, cwl_day=cwl_day,
            cwl_map_side=cwl_map_side, show_skips=show_skips, cwl_season=selected_season
        ).pack()
    )
    clan_side_button = InlineKeyboardButton(
        text='↔️ Карта клана',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_map_day, cwl_day=cwl_day,
            cwl_map_side=CWLMapSide.clan, show_skips=show_skips, cwl_season=selected_season
        ).pack()
    )
    opponent_side_button = InlineKeyboardButton(
        text='↔️ Карта противника',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_map_day, cwl_day=cwl_day,
            cwl_map_side=CWLMapSide.opponent, show_skips=show_skips, cwl_season=selected_season
        ).pack()
    )
    hide_skips_button = InlineKeyboardButton(
        text='🔼 Свернуть',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_map_day, cwl_day=cwl_day,
            cwl_map_side=cwl_map_side, show_skips=False, cwl_season=selected_season
        ).pack()
    )
    show_skips_button = InlineKeyboardButton(
        text='🔽 Развернуть',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_map_day, cwl_day=cwl_day,
            cwl_map_side=cwl_map_side, show_skips=True, cwl_season=selected_season
        ).pack()
    )
    show_half = is_double_cwl_month(cwl_season, seasons) if cwl_season is not None else False
    if dm.of.state(cwlw) in ['preparation']:
        text += dm.of.cwlw_preparation(cwlw, cwl_season, show_half, cwl_day, False, None, None)
        button_upper_row.append(update_button)
    elif dm.of.state(cwlw) in ['inWar', 'warEnded']:
        clan_map_position_by_player = dm.of.calculate_map_positions(cwlw['clan']['members'])
        opponent_map_position_by_player = dm.of.calculate_map_positions(cwlw['opponent']['members'])
        text += (
            f'{dm.of.cwlw_in_war_or_war_ended(cwlw, cwl_season, show_half, cwl_day, False, None, None)}'
            f'\n'
        )
        if cwl_map_side == CWLMapSide.opponent:
            text += 'Карта противника:\n'
            text += dm.of.get_map(
                clan_map_position_by_player, opponent_map_position_by_player, cwlw['clan'], cwlw['opponent']
            )
            button_upper_row.append(clan_side_button)
            if show_skips:
                cwlw_members = []
                for cwlw_member in cwlw['clan']['members']:
                    cwlw_members.append(
                        WarMember(
                            player_tag=cwlw_member['tag'], attacks_spent=len(cwlw_member.get('attacks', [])), attacks_limit=1
                        )
                    )
                text += (
                    f'\n'
                    f'\n'
                    f'Не проатаковавшие:'
                    f'\n'
                    f'{await dm.skips(chat_id=chat_id, players=cwlw_members, ping=False, desired_attacks_spent=1)}'
                )
                button_upper_row.append(hide_skips_button)
            else:
                button_upper_row.append(show_skips_button)
        else:
            text += 'Карта клана:\n'
            text += dm.of.get_map(
                opponent_map_position_by_player, clan_map_position_by_player, cwlw['opponent'], cwlw['clan']
            )
            button_upper_row.append(opponent_side_button)
        button_upper_row.append(update_button)
    else:
        text += f'Информация об ЛВК отсутствует\n'
        button_upper_row.append(update_button)
    if cwlw is not None:
        previous_cwl_day_button = InlineKeyboardButton(
            text=f'⬅️ День {cwl_day}',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_map_day, cwl_day=cwl_day - 1,
                cwl_map_side=cwl_map_side, show_skips=show_skips, cwl_season=selected_season
            ).pack()
        )
        next_cwl_day_button = InlineKeyboardButton(
            text=f'➡️ День {cwl_day + 2}',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_map_day, cwl_day=cwl_day + 1,
                cwl_map_side=cwl_map_side, show_skips=show_skips, cwl_season=selected_season
            ).pack()
        )
        all_cwl_days_button = InlineKeyboardButton(
            text='🧾 Все дни',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_map_all_days,
                cwl_map_side=cwl_map_side, show_skips=show_skips, cwl_season=selected_season
            ).pack()
        )
        if cwl_day > 0:
            button_lower_row.append(previous_cwl_day_button)
        if cwl_day < len(cwl_wars) - 1:
            button_lower_row.append(next_cwl_day_button)
        button_lower_row.append(all_cwl_days_button)
    season_nav_row = build_cwl_season_nav_row(
        dm, OutputView.cwl_map_day, OutputView.cwl_map_all_seasons,
        cwl_season, seasons, selected_season, back_cwl_day=cwl_day,
        cwl_map_side=cwl_map_side, show_skips=show_skips
    )
    button_rows = []
    if len(button_upper_row) > 0:
        button_rows.append(button_upper_row)
    if len(button_lower_row) > 0:
        button_rows.append(button_lower_row)
    if len(season_nav_row) > 0:
        button_rows.append(season_nav_row)
    if len(button_rows) > 0:
        keyboard = InlineKeyboardMarkup(inline_keyboard=button_rows)
    else:
        keyboard = None
    return text, ParseMode.HTML, keyboard


async def cwl_attacks(
        dm: DatabaseManager, callback_data: Optional[CWLCallbackFactory]
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    cwl_season, seasons, selected_season = await resolve_cwl_season(dm, callback_data)
    requested_day = callback_data.cwl_day if callback_data is not None else None
    cwl_day, cwlw, cwl_wars = await load_cwl_day_and_wars(dm, cwl_season, requested_day)
    if callback_data is not None and callback_data.cwl_attacks_side is not None:
        cwl_attacks_side = callback_data.cwl_attacks_side
    else:
        cwl_attacks_side = CWLAttacksSide.clan
    text = (
        f'<b>🗡️ Атаки в ЛВК</b>\n'
        f'\n'
    )
    button_upper_row = []
    button_lower_row = []
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_attacks_day, update=True, cwl_day=cwl_day,
            cwl_attacks_side=cwl_attacks_side, cwl_season=selected_season
        ).pack()
    )
    opponent_attacks_button = InlineKeyboardButton(
        text='↔️ Атаки противника',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_attacks_day, cwl_day=cwl_day,
            cwl_attacks_side=CWLAttacksSide.opponent, cwl_season=selected_season
        ).pack()
    )
    clan_attacks_button = InlineKeyboardButton(
        text='↔️ Атаки клана',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_attacks_day, cwl_day=cwl_day,
            cwl_attacks_side=CWLAttacksSide.clan, cwl_season=selected_season
        ).pack()
    )
    show_half = is_double_cwl_month(cwl_season, seasons) if cwl_season is not None else False
    if dm.of.state(cwlw) in ['preparation']:
        if cwl_attacks_side == CWLAttacksSide.clan:
            rows = await dm.acquired_connection.fetch('''
                SELECT
                    player_tag, player_name,
                    town_hall_level, barbarian_king_level, archer_queen_level, minion_prince_level, grand_warden_level, royal_champion_level, dragon_duke_level
                FROM player
                WHERE clan_tag = $1
            ''', dm.clan_tag)
            clan_map_position_by_player = dm.of.calculate_map_positions(cwlw['clan']['members'])
            text += (
                f'{dm.of.cwlw_preparation(cwlw, cwl_season, show_half, cwl_day, False, None, None)}'
                f'\n'
                f'Список участников дня ЛВК клана:\n'
                f'{dm.of.war_members(cwlw['clan']['members'], clan_map_position_by_player, rows)}'
            )
            button_upper_row.append(opponent_attacks_button)
        else:
            rows = await dm.acquired_connection.fetch('''
                SELECT
                    player_tag, player_name,
                    town_hall_level, barbarian_king_level, archer_queen_level, minion_prince_level, grand_warden_level, royal_champion_level, dragon_duke_level
                FROM opponent_player
                WHERE clan_tag = $1
            ''', cwlw['opponent']['tag'])
            opponent_map_position_by_player = dm.of.calculate_map_positions(cwlw['opponent']['members'])
            text += (
                f'{dm.of.cwlw_preparation(cwlw, cwl_season, show_half, cwl_day, False, None, None)}'
                f'\n'
                f'Список участников дня ЛВК противника:\n'
                f'{dm.of.war_members(cwlw['opponent']['members'], opponent_map_position_by_player, rows)}'
            )
            button_upper_row.append(clan_attacks_button)
        button_upper_row.append(update_button)
    elif dm.of.state(cwlw) in ['inWar', 'warEnded']:
        clan_map_position_by_player = dm.of.calculate_map_positions(cwlw['clan']['members'])
        opponent_map_position_by_player = dm.of.calculate_map_positions(cwlw['opponent']['members'])
        text += (
            f'{dm.of.cwlw_in_war_or_war_ended(cwlw, cwl_season, show_half, cwl_day, False, None, None)}'
            f'\n'
        )
        if cwl_attacks_side == CWLAttacksSide.clan:
            text += (
                f'Атаки клана:\n'
                f'\n'
                f'{dm.of.get_attacks(
                    clan_map_position_by_player, opponent_map_position_by_player, cwlw['clan'], cwlw['opponent'], 1
                )}'
            )
            button_upper_row.append(opponent_attacks_button)
        else:
            text += (
                f'Атаки противника:\n'
                f'\n'
                f'{dm.of.get_attacks(
                    opponent_map_position_by_player, clan_map_position_by_player, cwlw['opponent'], cwlw['clan'], 1
                )}'
            )
            button_upper_row.append(clan_attacks_button)
        button_upper_row.append(update_button)
    else:
        text += f'Информация об ЛВК отсутствует\n'
        button_upper_row.append(update_button)
    if cwlw is not None:
        previous_cwl_day_button = InlineKeyboardButton(
            text=f'⬅️ День {cwl_day}',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_attacks_day, cwl_day=cwl_day - 1,
                cwl_attacks_side=cwl_attacks_side, cwl_season=selected_season
            ).pack()
        )
        next_cwl_day_button = InlineKeyboardButton(
            text=f'➡️ День {cwl_day + 2}',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_attacks_day, cwl_day=cwl_day + 1,
                cwl_attacks_side=cwl_attacks_side, cwl_season=selected_season
            ).pack()
        )
        all_cwl_days_button = InlineKeyboardButton(
            text='🧾 Все дни',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_attacks_all_days,
                cwl_attacks_side=cwl_attacks_side, cwl_season=selected_season
            ).pack()
        )
        if cwl_day > 0:
            button_lower_row.append(previous_cwl_day_button)
        if cwl_day < len(cwl_wars) - 1:
            button_lower_row.append(next_cwl_day_button)
        button_lower_row.append(all_cwl_days_button)
    season_nav_row = build_cwl_season_nav_row(
        dm, OutputView.cwl_attacks_day, OutputView.cwl_attacks_all_seasons,
        cwl_season, seasons, selected_season, back_cwl_day=cwl_day,
        cwl_attacks_side=cwl_attacks_side
    )
    button_rows = []
    if len(button_upper_row) > 0:
        button_rows.append(button_upper_row)
    if len(button_lower_row) > 0:
        button_rows.append(button_lower_row)
    if len(season_nav_row) > 0:
        button_rows.append(season_nav_row)
    if len(button_rows) > 0:
        keyboard = InlineKeyboardMarkup(inline_keyboard=button_rows)
    else:
        keyboard = None
    return text, ParseMode.HTML, keyboard


async def cwl_rating_list(
        dm: DatabaseManager, callback_data: Optional[CWLCallbackFactory]
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    if callback_data is not None and callback_data.count_bonus_points is not None:
        count_bonus_points = callback_data.count_bonus_points
    else:
        count_bonus_points = True
    text = (
        f'<b>🪙 Рейтинг участников ЛВК ({'с бонусами' if count_bonus_points else 'без бонусов'})</b>\n'
        f'\n'
    )
    if not await dm.load_clan_war_league_rating_config():
        text += f'Рейтинг выключен'
        return text, ParseMode.HTML, None
    cwl_season, seasons, selected_season = await resolve_cwl_season(dm, callback_data)
    cwlws = await dm.load_clan_war_league_own_wars(cwl_season) if cwl_season is not None else None
    if not cwlws:
        text += f'Информация об ЛВК отсутствует\n'
        season_nav_row = build_cwl_season_nav_row(
            dm, OutputView.cwl_rating_list, OutputView.cwl_rating_all_seasons,
            cwl_season, seasons, selected_season, count_bonus_points=count_bonus_points
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[season_nav_row]) if season_nav_row else None
        return text, ParseMode.HTML, keyboard
    show_half = is_double_cwl_month(cwl_season, seasons)
    player_tags = await dm.get_cwl_ratings(cwl_season, cwlws, count_bonus_points)
    text += (
        f'Сезон ЛВК: {dm.of.season(cwl_season, show_half)}\n'
        f'\n'
    )
    details_button = InlineKeyboardButton(
        text='📋 Подробнее',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_rating_choose, count_bonus_points=count_bonus_points, cwl_season=selected_season
        ).pack()
    )
    count_bonus_points_button = InlineKeyboardButton(
        text='🪙 Без бонусов' if count_bonus_points else '🪙 С бонусами',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_rating_list, count_bonus_points=not count_bonus_points, cwl_season=selected_season
        ).pack()
    )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_rating_list, count_bonus_points=count_bonus_points,
            cwl_season=selected_season, update=True
        ).pack()
    )
    rules_button = InlineKeyboardButton(
        text='❓ Правила',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_rating_rules, count_bonus_points=count_bonus_points, cwl_season=selected_season
        ).pack()
    )
    for i, (player_tag, r) in enumerate(sorted(player_tags.items(), key=lambda x: x[1].total_points, reverse=True)):
        text += f'{i + 1}. {dm.of.to_html(dm.load_name(player_tag))}: {dm.of.format_and_rstrip(r.total_points, 3)} 🪙\n'
    if len(player_tags) == 0:
        text += f'Список пуст\n'
    button_rows = [[details_button, count_bonus_points_button, rules_button], [update_button]]
    season_nav_row = build_cwl_season_nav_row(
        dm, OutputView.cwl_rating_list, OutputView.cwl_rating_all_seasons,
        cwl_season, seasons, selected_season, count_bonus_points=count_bonus_points
    )
    if season_nav_row:
        button_rows.append(season_nav_row)
    keyboard = InlineKeyboardMarkup(inline_keyboard=button_rows)
    return text, ParseMode.HTML, keyboard


async def cwl_rating_choose(
        dm: DatabaseManager, callback_data: Optional[CWLCallbackFactory]
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    if callback_data is not None and callback_data.count_bonus_points is not None:
        count_bonus_points = callback_data.count_bonus_points
    else:
        count_bonus_points = True
    text = (
        f'<b>🪙 Рейтинг участников ЛВК ({'с бонусами' if count_bonus_points else 'без бонусов'})</b>\n'
        f'\n'
    )
    if not await dm.load_clan_war_league_rating_config():
        text += f'Рейтинг выключен'
        return text, ParseMode.HTML, None
    cwl_season, seasons, selected_season = await resolve_cwl_season(dm, callback_data)
    cwlws = await dm.load_clan_war_league_own_wars(cwl_season) if cwl_season is not None else None
    if not cwlws:
        text += f'Информация об ЛВК отсутствует\n'
        return text, ParseMode.HTML, None
    show_half = is_double_cwl_month(cwl_season, seasons)
    text += (
        f'Сезон ЛВК: {dm.of.season(cwl_season, show_half)}\n'
        f'\n'
        f'Выберите участника ЛВК:'
    )
    player_tags = await dm.get_cwl_ratings(cwl_season, cwlws, count_bonus_points)
    button_rows = [[
        InlineKeyboardButton(
            text=f'{dm.of.bidi_isolate(dm.load_name(player_tag))}: {dm.of.format_and_rstrip(r.total_points, 3)} 🪙\n',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_rating_details,
                count_bonus_points=count_bonus_points,
                player_tag=player_tag,
                cwl_season=selected_season
            ).pack()
        )] for i, (player_tag, r) in enumerate(sorted(player_tags.items(), key=lambda x: x[1].total_points, reverse=True))
    ]
    back_button = InlineKeyboardButton(
        text='⬅️ Назад',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_rating_list, count_bonus_points=count_bonus_points, cwl_season=selected_season
        ).pack()
    )
    count_bonus_points_button = InlineKeyboardButton(
        text='🪙 Без бонусов' if count_bonus_points else '🪙 С бонусами',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_rating_choose, count_bonus_points=not count_bonus_points, cwl_season=selected_season
        ).pack()
    )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_rating_choose, count_bonus_points=count_bonus_points,
            cwl_season=selected_season, update=True
        ).pack()
    )
    button_rows.append([back_button, count_bonus_points_button, update_button])
    keyboard = InlineKeyboardMarkup(inline_keyboard=button_rows)
    return text, ParseMode.HTML, keyboard


async def cwl_rating_details(
        dm: DatabaseManager, callback_data: Optional[CWLCallbackFactory]
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    if callback_data is not None and callback_data.count_bonus_points is not None:
        count_bonus_points = callback_data.count_bonus_points
    else:
        count_bonus_points = True
    text = (
        f'<b>🪙 Рейтинг игрока {dm.of.to_html(dm.load_name(callback_data.player_tag))} ({'с бонусами' if count_bonus_points else 'без бонусов'})</b>\n'
        f'\n'
    )
    if not await dm.load_clan_war_league_rating_config():
        text += f'Рейтинг выключен'
        return text, ParseMode.HTML, None
    cwl_season, seasons, selected_season = await resolve_cwl_season(dm, callback_data)
    cwlws = await dm.load_clan_war_league_own_wars(cwl_season) if cwl_season is not None else None
    if not cwlws:
        text += f'Информация об ЛВК отсутствует\n'
        return text, ParseMode.HTML, None
    show_half = is_double_cwl_month(cwl_season, seasons)
    wars_ended = sum(dm.of.state(cwlw) == 'warEnded' for cwlw in cwlws)
    player_tags = await dm.get_cwl_ratings(cwl_season, cwlws, count_bonus_points)
    back_button = InlineKeyboardButton(
        text='⬅️ Назад',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_rating_choose, count_bonus_points=count_bonus_points, cwl_season=selected_season
        ).pack()
    )
    count_bonus_points_button = InlineKeyboardButton(
        text='🪙 Без бонусов' if count_bonus_points else '🪙 С бонусами',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_rating_details, player_tag=callback_data.player_tag,
            count_bonus_points=not count_bonus_points, cwl_season=selected_season
        ).pack()
    )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_rating_details,
            player_tag=callback_data.player_tag,
            count_bonus_points=count_bonus_points,
            cwl_season=selected_season,
            update=True
        ).pack()
    )
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[back_button, count_bonus_points_button, update_button]])
    r = player_tags.get(callback_data.player_tag)
    if r is None:
        text += f'Информация об игроке отсутствует\n'
        return text, ParseMode.HTML, keyboard
    text += (
        f'Сезон ЛВК: {dm.of.season(cwl_season, show_half)}\n'
        f'\n'
        f'Итого баллов: {dm.of.format_and_rstrip(r.total_points, 3)} 🪙\n\n'
    )
    if len(r.attack_new_stars) > 0:
        text += (
            f'Награды за атаки: {dm.of.format_and_rstrip(
                r.total_attack_new_stars_points +
                r.total_attack_destruction_percentage_points +
                r.total_attack_map_position_points, 3
            )} 🪙\n'
            f'{dm.of.format_and_rstrip(r.total_attack_new_stars_points, 3)} 🪙 '
            f'({', '.join(map(lambda x: f'{x} ⭐', r.attack_new_stars))})\n'
            f'{dm.of.format_and_rstrip(r.total_attack_destruction_percentage_points, 3)} 🪙 '
            f'({', '.join(map(lambda x: f'{x}%', r.attack_destruction_percentage))})\n'
            f'{dm.of.format_and_rstrip(r.total_attack_map_position_points, 3)} 🪙 '
            f'({', '.join(map(lambda x: f'#{x}', r.attack_map_position))})\n\n'
        )
    if r.total_attack_skips_points != 0:
        text += (
            f'Штраф за пропуски: {dm.of.format_and_rstrip(r.total_attack_skips_points, 3)} 🪙 '
            f'({dm.of.skips_count_to_text(wars_ended - len(r.attack_new_stars))})\n\n'
        )
    if len(r.defense_stars) > 0:
        text += (
            f'Награды за оборону: {dm.of.format_and_rstrip(
                r.total_defense_stars_points +
                r.total_defense_destruction_percentage_points, 3
            )} 🪙\n'
            f'{dm.of.format_and_rstrip(r.total_defense_stars_points, 3)} 🪙 '
            f'({', '.join(map(lambda x: f'{x} ⭐', r.defense_stars))})\n'
            f'{dm.of.format_and_rstrip(r.total_defense_destruction_percentage_points, 3)} 🪙 '
            f'({', '.join(map(lambda x: f'{x}%', r.defense_destruction_percentage))})\n\n'
        )
    if r.total_bonus_points != 0:
        text += f'Бонусы: {dm.of.format_and_rstrip(r.total_bonus_points, 3)} 🪙'
    return text, ParseMode.HTML, keyboard


async def cwl_rating_rules(
        dm: DatabaseManager, callback_data: Optional[CWLCallbackFactory]
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    selected_season = callback_data.cwl_season if callback_data is not None else None
    count_bonus_points = callback_data.count_bonus_points if callback_data is not None else None
    text = f'<b>🪙 Правила рейтинга участников ЛВК</b>\n'
    if not await dm.load_clan_war_league_rating_config():
        text += (
            f'\n'
            f'Рейтинг выключен'
        )
        return text, ParseMode.HTML, None
    text += dm.of.full_dedent(f'''
        <b>Награды за атаки:</b>
        За атаку на 3 звезды даётся {dm.of.points_count_to_text(dm.cwl_rating_config.attack_stars_points[3])}, на 2 звезды — {dm.of.points_count_to_text(dm.cwl_rating_config.attack_stars_points[2])}, на 1 звезду — {dm.of.points_count_to_text(dm.cwl_rating_config.attack_stars_points[1])}, за 0 звезд или пропуск атаки — {dm.of.points_count_to_text(dm.cwl_rating_config.attack_stars_points[0])}. При этом количество звёзд определяется как разница между результатом атаки и последней атакой (в случае, если игрок атаковал уже атакованную базу). Также за каждую атаку начисляются баллы по формуле: [процент разрушения] * {dm.of.points_count_to_text(dm.cwl_rating_config.attack_destruction_points)}. Вне зависимости от результата атаки начисляются баллы по формуле: (31 - [номер места противника на карте]) * {dm.of.points_count_to_text(dm.cwl_rating_config.attack_map_position_points)}.
        
        <b>Штрафы за пропуски:</b>
        За неучастие в раундах ЛВК штрафы начисляются в зависимости от количества пропусков: 0 пропусков — {dm.of.points_count_to_text(dm.cwl_rating_config.attack_skip_points[0])}, 1 пропуск — {dm.of.points_count_to_text(dm.cwl_rating_config.attack_skip_points[1])}, 2 пропуска — {dm.of.points_count_to_text(dm.cwl_rating_config.attack_skip_points[2])}, 3 пропуска — {dm.of.points_count_to_text(dm.cwl_rating_config.attack_skip_points[3])}, 4 пропуска — {dm.of.points_count_to_text(dm.cwl_rating_config.attack_skip_points[4])}, 5 пропусков — {dm.of.points_count_to_text(dm.cwl_rating_config.attack_skip_points[5])}, 6 пропусков — {dm.of.points_count_to_text(dm.cwl_rating_config.attack_skip_points[6])}, 7 пропусков — {dm.of.points_count_to_text(dm.cwl_rating_config.attack_skip_points[7])}.
        
        <b>Награды за оборону:</b>
        Если базу игрока атаковали на 0 звёзд, ему начисляется {dm.of.points_count_to_text(dm.cwl_rating_config.defense_stars_points[0])}, на 1 звезду — {dm.of.points_count_to_text(dm.cwl_rating_config.defense_stars_points[1])}, на 2 звезды — {dm.of.points_count_to_text(dm.cwl_rating_config.defense_stars_points[2])}. Также (в случае, если базу игрока атаковали) начисляются бонусы по формуле: (100 - [процент разрушения]) * {dm.of.points_count_to_text(dm.cwl_rating_config.defense_destruction_points)}.
        ''')
    back_button = InlineKeyboardButton(
        text='⬅️ Назад',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_rating_list, count_bonus_points=count_bonus_points, cwl_season=selected_season
        ).pack()
    )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_rating_rules, count_bonus_points=count_bonus_points,
            cwl_season=selected_season, update=True
        ).pack()
    )
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[back_button, update_button]])
    return text, ParseMode.HTML, keyboard


async def cwl_skips(
        dm: DatabaseManager, chat_id: int, callback_data: Optional[CWLCallbackFactory]
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    cwl_season, seasons, selected_season = await resolve_cwl_season(dm, callback_data)
    requested_day = callback_data.cwl_day if callback_data is not None else None
    cwl_day, cwlw, cwl_wars = await load_cwl_day_and_wars(dm, cwl_season, requested_day)
    text = (
        f'<b>🕒 Не проатаковавшие в ЛВК</b>\n'
        f'\n'
    )
    button_upper_row = []
    button_lower_row = []
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_skips_day, update=True, cwl_day=cwl_day, cwl_season=selected_season
        ).pack()
    )
    show_half = is_double_cwl_month(cwl_season, seasons) if cwl_season is not None else False
    if dm.of.state(cwlw) in ['preparation']:
        text += dm.of.cwlw_preparation(cwlw, cwl_season, show_half, cwl_day, False, None, None)
        button_upper_row.append(update_button)
    elif dm.of.state(cwlw) in ['inWar', 'warEnded']:
        cwlw_members = []
        for cwlw_member in cwlw['clan']['members']:
            cwlw_members.append(
                WarMember(
                    player_tag=cwlw_member['tag'], attacks_spent=len(cwlw_member.get('attacks', [])), attacks_limit=1
                )
            )
        text += (
            f'{dm.of.cwlw_in_war_or_war_ended(cwlw, cwl_season, show_half, cwl_day, False, None, None)}'
            f'\n'
            f'{await dm.skips(chat_id=chat_id, players=cwlw_members, ping=False, desired_attacks_spent=1)}'
        )
        button_upper_row.append(update_button)
    else:
        text += f'Информация об ЛВК отсутствует\n'
        button_upper_row.append(update_button)
    if cwlw is not None:
        previous_cwl_day_button = InlineKeyboardButton(
            text=f'⬅️ День {cwl_day}',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_skips_day, cwl_day=cwl_day - 1, cwl_season=selected_season
            ).pack()
        )
        next_cwl_day_button = InlineKeyboardButton(
            text=f'➡️ День {cwl_day + 2}',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_skips_day, cwl_day=cwl_day + 1, cwl_season=selected_season
            ).pack()
        )
        all_cwl_days_button = InlineKeyboardButton(
            text='🧾 Все дни',
            callback_data=CWLCallbackFactory(
                output_view=OutputView.cwl_skips_all_days, cwl_season=selected_season
            ).pack()
        )
        if cwl_day > 0:
            button_lower_row.append(previous_cwl_day_button)
        if cwl_day < len(cwl_wars) - 1:
            button_lower_row.append(next_cwl_day_button)
        button_lower_row.append(all_cwl_days_button)
    season_nav_row = build_cwl_season_nav_row(
        dm, OutputView.cwl_skips_day, OutputView.cwl_skips_all_seasons,
        cwl_season, seasons, selected_season, back_cwl_day=cwl_day
    )
    button_rows = []
    if len(button_upper_row) > 0:
        button_rows.append(button_upper_row)
    if len(button_lower_row) > 0:
        button_rows.append(button_lower_row)
    if len(season_nav_row) > 0:
        button_rows.append(season_nav_row)
    if len(button_rows) > 0:
        keyboard = InlineKeyboardMarkup(inline_keyboard=button_rows)
    else:
        keyboard = None
    return text, ParseMode.HTML, keyboard


async def cwl_ping(dm: DatabaseManager, chat_id: int) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    text = (
        f'<b>🔔 Напоминание об атаках в ЛВК</b>\n'
        f'\n'
    )
    cwl_day, cwlw = await dm.load_clan_war_league_own_war()
    cwl_season, _ = await dm.load_clan_war_league()
    if dm.of.state(cwlw) in ['preparation']:
        text += dm.of.cwlw_preparation(cwlw, cwl_season, await dm.get_season_cwl_amount(cwl_season) == 2, cwl_day, False, None, None)
    elif dm.of.state(cwlw) in ['inWar', 'warEnded']:
        cwl_season, _ = await dm.load_clan_war_league()
        cwlw_members = []
        for cwlw_member in cwlw['clan']['members']:
            cwlw_members.append(
                WarMember(
                    player_tag=cwlw_member['tag'], attacks_spent=len(cwlw_member.get('attacks', [])), attacks_limit=1
                )
            )
        text += (
            f'{dm.of.cwlw_in_war_or_war_ended(cwlw, cwl_season, await dm.get_season_cwl_amount(cwl_season) == 2, cwl_day, False, None, None)}'
            f'\n'
            f'{await dm.skips(chat_id=chat_id, players=cwlw_members, ping=True, desired_attacks_spent=1)}'
        )
    else:
        text += 'Информация об ЛВК отсутствует'
    return text, ParseMode.HTML, None


async def cwl_list(
        dm: DatabaseManager, callback_data: Optional[CWLCallbackFactory]
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    if callback_data is not None and callback_data.cwl_list_order is not None:
        cwl_list_order = callback_data.cwl_list_order
    else:
        cwl_list_order = CWLListOrder.by_town_hall_and_heroes
    button_row = []
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_list, update=True, cwl_list_order=cwl_list_order
        ).pack()
    )
    order_by_town_hall_and_heroes_button = InlineKeyboardButton(
        text='⬇️ По ТХ и героям',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_list, cwl_list_order=CWLListOrder.by_town_hall_and_heroes
        ).pack()
    )
    order_by_trophies_button = InlineKeyboardButton(
        text='⬇️ По трофеям',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_list, cwl_list_order=CWLListOrder.by_trophies
        ).pack()
    )
    if cwl_list_order == CWLListOrder.by_town_hall_and_heroes:
        rows = await dm.acquired_connection.fetch('''
            SELECT
                player_name,
                town_hall_level, barbarian_king_level, archer_queen_level, minion_prince_level, grand_warden_level, royal_champion_level, dragon_duke_level
            FROM player
            WHERE clan_tag = $1 AND player.is_player_in_clan AND is_player_set_for_clan_war_league
            ORDER BY
                town_hall_level DESC,
                (barbarian_king_level + archer_queen_level + minion_prince_level + grand_warden_level + royal_champion_level + dragon_duke_level) DESC,
                player_name
        ''', dm.clan_tag)
        text = (
            f'<b>📋 Список участников ЛВК (⬇️ по ТХ и героям)</b>\n'
            f'\n'
        )
        button_row.append(order_by_trophies_button)
    else:
        rows = await dm.acquired_connection.fetch('''
            SELECT
                player_name,
                town_hall_level, barbarian_king_level, archer_queen_level, minion_prince_level, grand_warden_level, royal_champion_level, dragon_duke_level
            FROM player
            WHERE clan_tag = $1 AND player.is_player_in_clan AND is_player_set_for_clan_war_league
            ORDER BY home_village_trophies DESC
        ''', dm.clan_tag)
        text = (
            f'<b>📋 Список участников ЛВК (⬇️ по трофеям)</b>\n'
            f'\n'
        )
        button_row.append(order_by_town_hall_and_heroes_button)
    button_row.append(update_button)
    if len(rows) > 0:
        for i, row in enumerate(rows):
            text += (f'{i + 1}. {dm.of.to_html(row['player_name'])} {dm.of.get_player_info_with_emoji(
                row['town_hall_level'],
                row['barbarian_king_level'],
                row['archer_queen_level'],
                row['minion_prince_level'],
                row['grand_warden_level'],
                row['royal_champion_level'],
                row['dragon_duke_level']
            )}\n')
    else:
        text += 'Список пуст\n'
    keyboard = InlineKeyboardMarkup(inline_keyboard=[button_row])
    return text, ParseMode.HTML, keyboard


async def cwl_clans(
        dm: DatabaseManager, callback_data: Optional[CWLCallbackFactory]
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    cwl_season, seasons, selected_season = await resolve_cwl_season(dm, callback_data)
    cwl_wars = await dm.load_clan_war_league_last_day_wars(cwl_season) if cwl_season is not None else None
    text = (
        f'<b>📶 Уровни ТХ кланов в ЛВК</b>\n'
        f'\n'
    )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLCallbackFactory(
            output_view=OutputView.cwl_clans, update=True, cwl_season=selected_season
        ).pack()
    )
    button_rows = [[update_button]]
    season_nav_row = build_cwl_season_nav_row(
        dm, OutputView.cwl_clans, OutputView.cwl_clans_all_seasons,
        cwl_season, seasons, selected_season
    )
    if season_nav_row:
        button_rows.append(season_nav_row)
    keyboard = InlineKeyboardMarkup(inline_keyboard=button_rows)
    if cwl_wars is None:
        text += 'Информация об ЛВК отсутствует'
        return text, ParseMode.HTML, keyboard
    show_half = is_double_cwl_month(cwl_season, seasons)
    text += (
        f'Сезон: {dm.of.season(cwl_season, show_half)}\n'
        f'\n'
    )
    cwl_clan_list = []
    for cwl_war in cwl_wars:
        cwl_clan_list.append(cwl_war['clan'])
        cwl_clan_list.append(cwl_war['opponent'])
    cwl_clans_to_sort = []
    for cwl_clan in cwl_clan_list:
        cwl_members = []
        for cwl_clan_cwl_member in cwl_clan['members']:
            cwl_members.append(
                ClanWarLeagueMember(
                    town_hall_level=cwl_clan_cwl_member['townhallLevel'],
                    map_position=cwl_clan_cwl_member['mapPosition']
                )
            )
        cwl_members.sort(key=lambda cwl_member: cwl_member.map_position)
        cwl_clans_to_sort.append(
            ClanWarLeagueClan(
                clan_name=cwl_clan['name'],
                town_hall_levels=[cwl_m.town_hall_level for cwl_m in cwl_members],
                average_town_hall_level=dm.of.avg([cwl_m.town_hall_level for cwl_m in cwl_members])
            )
        )
    cwl_clans_to_sort.sort(key=lambda _cwl_clan: _cwl_clan.average_town_hall_level, reverse=True)
    for cwl_clan in cwl_clans_to_sort:
        text += (
            f'<b>{dm.of.to_html(cwl_clan.clan_name)}</b>\n'
            f'Уровни ТХ: {', '.join([str(town_hall_level) for town_hall_level in cwl_clan.town_hall_levels])}\n'
            f'Средний уровень ТХ: '
            f'{dm.of.get_town_hall_emoji(int(round(cwl_clan.average_town_hall_level)))} '
            f'{cwl_clan.average_town_hall_level}\n'
            f'\n'
        )
    return text, ParseMode.HTML, keyboard


async def cwl_days_list(
        dm: DatabaseManager, callback_data: CWLCallbackFactory
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    cwl_season, seasons, selected_season = await resolve_cwl_season(dm, callback_data)
    view_config = {
        OutputView.cwl_info_all_days: ('⚔️ Информация об ЛВК', OutputView.cwl_info_day, OutputView.cwl_info_all_seasons),
        OutputView.cwl_map_all_days: ('🗺️ Карта ЛВК', OutputView.cwl_map_day, OutputView.cwl_map_all_seasons),
        OutputView.cwl_attacks_all_days: ('🗡️ Атаки в ЛВК', OutputView.cwl_attacks_day, OutputView.cwl_attacks_all_seasons),
        OutputView.cwl_skips_all_days: ('🕒 Не проатаковавшие в ЛВК', OutputView.cwl_skips_day, OutputView.cwl_skips_all_seasons)
    }
    title, button_output_view, all_seasons_view = view_config[callback_data.output_view]
    show_half = is_double_cwl_month(cwl_season, seasons) if cwl_season is not None else False
    if cwl_season is None:
        text = (
            f'<b>{title}</b>\n'
            f'\n'
            f'Информация об ЛВК отсутствует\n'
        )
        cwl_wars = []
    else:
        text = (
            f'<b>{title}</b>\n'
            f'\n'
            f'Сезон: {dm.of.season(cwl_season, show_half)}\n'
            f'\n'
            f'Выберите день:\n'
        )
        cwl_wars = await dm.load_clan_war_league_own_wars(cwl_season) or []
    preserved_kwargs = {
        'show_opponent_info': callback_data.show_opponent_info,
        'cwl_map_side': callback_data.cwl_map_side,
        'cwl_attacks_side': callback_data.cwl_attacks_side,
        'show_skips': callback_data.show_skips
    }
    cwl_day_titles = []
    for cwl_day, cwl_war in enumerate(cwl_wars):
        cwl_clan, cwl_opponent = cwl_war['clan'], cwl_war['opponent']
        emoji = dm.of.war_state_emoji(
            dm.of.state(cwl_war),
            cwl_clan.get('stars'), cwl_clan.get('destructionPercentage'),
            cwl_opponent.get('stars'), cwl_opponent.get('destructionPercentage')
        )
        cwl_day_emoji_and_number = f'{emoji} {cwl_day + 1}. ' if emoji else ''
        cwl_day_titles.append(
            f'{cwl_day_emoji_and_number}{dm.of.bidi_isolate(cwl_clan['name'])} vs {dm.of.bidi_isolate(cwl_opponent['name'])}'
        )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLCallbackFactory(
            output_view=callback_data.output_view,
            update=True,
            cwl_season=selected_season,
            **preserved_kwargs
        ).pack()
    )
    button_rows = [[InlineKeyboardButton(
        text=cwl_day_title,
        callback_data=CWLCallbackFactory(
            output_view=button_output_view,
            cwl_day=i,
            cwl_season=selected_season,
            **preserved_kwargs
        ).pack()
    )] for i, cwl_day_title in enumerate(cwl_day_titles)]
    season_nav_row = build_cwl_season_nav_row(
        dm, callback_data.output_view, all_seasons_view,
        cwl_season, seasons, selected_season,
        **preserved_kwargs
    )
    if season_nav_row:
        button_rows.append(season_nav_row)
    button_rows.append([update_button])
    keyboard = InlineKeyboardMarkup(inline_keyboard=button_rows)
    return text, ParseMode.HTML, keyboard


async def cwl_seasons_list(
        dm: DatabaseManager, callback_data: CWLCallbackFactory
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    view_config = {
        OutputView.cwl_info_all_seasons: ('⚔️ Информация об ЛВК', OutputView.cwl_info_day),
        OutputView.cwl_map_all_seasons: ('🗺️ Карта ЛВК', OutputView.cwl_map_day),
        OutputView.cwl_attacks_all_seasons: ('🗡️ Атаки в ЛВК', OutputView.cwl_attacks_day),
        OutputView.cwl_skips_all_seasons: ('🕒 Не проатаковавшие в ЛВК', OutputView.cwl_skips_day),
        OutputView.cwl_rating_all_seasons: ('🪙 Рейтинг участников ЛВК', OutputView.cwl_rating_list),
        OutputView.cwl_clans_all_seasons: ('📶 Уровни ТХ кланов в ЛВК', OutputView.cwl_clans)
    }
    title, target_view = view_config[callback_data.output_view]
    seasons = await dm.load_clan_war_league_seasons()
    seasons_desc = list(reversed(seasons))
    total = len(seasons_desc)
    total_pages = max(1, (total + CWL_PAGE_SIZE - 1) // CWL_PAGE_SIZE)
    if callback_data.page is not None:
        page = callback_data.page
    elif callback_data.cwl_season is not None and callback_data.cwl_season in seasons_desc:
        page = seasons_desc.index(callback_data.cwl_season) // CWL_PAGE_SIZE
    else:
        page = 0
    page = max(0, min(page, total_pages - 1))
    page_seasons = seasons_desc[page * CWL_PAGE_SIZE:(page + 1) * CWL_PAGE_SIZE]
    preserved_kwargs = {
        'show_opponent_info': callback_data.show_opponent_info,
        'cwl_map_side': callback_data.cwl_map_side,
        'cwl_attacks_side': callback_data.cwl_attacks_side,
        'show_skips': callback_data.show_skips,
        'count_bonus_points': callback_data.count_bonus_points
    }
    if total == 0:
        text = (
            f'<b>{title}</b>\n'
            f'\n'
            f'Информация об ЛВК отсутствует\n'
        )
    elif total_pages > 1:
        text = (
            f'<b>{title}</b>\n'
            f'\n'
            f'Выберите сезон (стр. {page + 1} / {total_pages}):\n'
        )
    else:
        text = (
            f'<b>{title}</b>\n'
            f'\n'
            f'Выберите сезон:\n'
        )
    button_rows = [[InlineKeyboardButton(
        text=dm.of.season(season, is_double_cwl_month(season, seasons)).capitalize(),
        callback_data=CWLCallbackFactory(
            output_view=target_view,
            cwl_season=season,
            **preserved_kwargs
        ).pack()
    )] for season in page_seasons]
    if total_pages > 1:
        pagination_row = []
        if page > 0:
            pagination_row.append(InlineKeyboardButton(
                text=f'⬅️ Стр. {page}',
                callback_data=CWLCallbackFactory(
                    output_view=callback_data.output_view,
                    cwl_season=callback_data.cwl_season,
                    cwl_day=callback_data.cwl_day,
                    page=page - 1,
                    **preserved_kwargs
                ).pack()
            ))
        if page < total_pages - 1:
            pagination_row.append(InlineKeyboardButton(
                text=f'➡️ Стр. {page + 2}',
                callback_data=CWLCallbackFactory(
                    output_view=callback_data.output_view,
                    cwl_season=callback_data.cwl_season,
                    cwl_day=callback_data.cwl_day,
                    page=page + 1,
                    **preserved_kwargs
                ).pack()
            ))
        button_rows.append(pagination_row)
    back_button = InlineKeyboardButton(
        text='⬅️ Назад',
        callback_data=CWLCallbackFactory(
            output_view=target_view,
            cwl_season=callback_data.cwl_season,
            cwl_day=callback_data.cwl_day,
            **preserved_kwargs
        ).pack()
    )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLCallbackFactory(
            output_view=callback_data.output_view,
            update=True,
            cwl_season=callback_data.cwl_season,
            cwl_day=callback_data.cwl_day,
            page=page,
            **preserved_kwargs
        ).pack()
    )
    button_rows.append([back_button, update_button])
    keyboard = InlineKeyboardMarkup(inline_keyboard=button_rows)
    return text, ParseMode.HTML, keyboard


@router.message(Command('cwl_info'))
async def command_cwl_info(message: Message, dm: DatabaseManager) -> None:
    text, parse_mode, reply_markup = await cwl_info(dm, None)
    reply_from_bot = await message.reply(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
    await dm.dump_message_owner(reply_from_bot, message.from_user)


@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_info_day))
async def callback_cwl_info(
        callback_query: CallbackQuery, callback_data: CWLCallbackFactory, dm: DatabaseManager
) -> None:
    user_is_message_owner = await dm.is_user_message_owner(callback_query.message, callback_query.from_user)
    if not user_is_message_owner and not callback_data.update:
        await callback_query.answer('Эта кнопка не работает для вас')
    else:
        text, parse_mode, reply_markup = await cwl_info(dm, callback_data)
        with suppress(TelegramBadRequest):
            await callback_query.message.edit_text(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
        if callback_data.update:
            await callback_query.answer('Сообщение обновлено')
        else:
            await callback_query.answer()


@router.message(Command('cwl_map'))
async def command_cwl_map(message: Message, dm: DatabaseManager) -> None:
    chat_id = await dm.get_group_chat_id(message)
    text, parse_mode, reply_markup = await cwl_map(dm, None, chat_id)
    reply_from_bot = await message.reply(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
    await dm.dump_message_owner(reply_from_bot, message.from_user)


@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_map_day))
async def callback_cwl_map(
        callback_query: CallbackQuery, callback_data: CWLCallbackFactory, dm: DatabaseManager
) -> None:
    user_is_message_owner = await dm.is_user_message_owner(callback_query.message, callback_query.from_user)
    if not user_is_message_owner and not callback_data.update:
        await callback_query.answer('Эта кнопка не работает для вас')
    else:
        chat_id = await dm.get_group_chat_id(callback_query.message)
        text, parse_mode, reply_markup = await cwl_map(dm, callback_data, chat_id)
        with suppress(TelegramBadRequest):
            await callback_query.message.edit_text(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
        if callback_data.update:
            await callback_query.answer('Сообщение обновлено')
        else:
            await callback_query.answer()


@router.message(Command('cwl_attacks'))
async def command_cwl_attacks(message: Message, dm: DatabaseManager) -> None:
    text, parse_mode, reply_markup = await cwl_attacks(dm, None)
    reply_from_bot = await message.reply(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
    await dm.dump_message_owner(reply_from_bot, message.from_user)


@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_attacks_day))
async def callback_cwl_attacks(
        callback_query: CallbackQuery, callback_data: CWLCallbackFactory, dm: DatabaseManager
) -> None:
    user_is_message_owner = await dm.is_user_message_owner(callback_query.message, callback_query.from_user)
    if not user_is_message_owner and not callback_data.update:
        await callback_query.answer('Эта кнопка не работает для вас')
    else:
        text, parse_mode, reply_markup = await cwl_attacks(dm, callback_data)
        with suppress(TelegramBadRequest):
            await callback_query.message.edit_text(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
        if callback_data.update:
            await callback_query.answer('Сообщение обновлено')
        else:
            await callback_query.answer()


@router.message(Command('cwl_skips'))
async def command_cwl_skips(message: Message, dm: DatabaseManager) -> None:
    chat_id = await dm.get_group_chat_id(message)
    text, parse_mode, reply_markup = await cwl_skips(dm, chat_id, None)
    reply_from_bot = await message.reply(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
    await dm.dump_message_owner(reply_from_bot, message.from_user)


@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_skips_day))
async def callback_cwl_skips(
        callback_query: CallbackQuery, callback_data: CWLCallbackFactory, dm: DatabaseManager
) -> None:
    user_is_message_owner = await dm.is_user_message_owner(callback_query.message, callback_query.from_user)
    if not user_is_message_owner and not callback_data.update:
        await callback_query.answer('Эта кнопка не работает для вас')
    else:
        chat_id = await dm.get_group_chat_id(callback_query.message)
        text, parse_mode, reply_markup = await cwl_skips(dm, chat_id, callback_data)
        with suppress(TelegramBadRequest):
            await callback_query.message.edit_text(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
        if callback_data.update:
            await callback_query.answer('Сообщение обновлено')
        else:
            await callback_query.answer()


@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_info_all_days))
@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_map_all_days))
@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_attacks_all_days))
@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_skips_all_days))
async def callback_cwl_all_days_list(
        callback_query: CallbackQuery, callback_data: CWLCallbackFactory, dm: DatabaseManager
) -> None:
    user_is_message_owner = await dm.is_user_message_owner(callback_query.message, callback_query.from_user)
    if not user_is_message_owner and not callback_data.update:
        await callback_query.answer('Эта кнопка не работает для вас')
    else:
        text, parse_mode, reply_markup = await cwl_days_list(dm, callback_data)
        with suppress(TelegramBadRequest):
            await callback_query.message.edit_text(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
        if callback_data.update:
            await callback_query.answer('Сообщение обновлено')
        else:
            await callback_query.answer()


@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_info_all_seasons))
@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_map_all_seasons))
@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_attacks_all_seasons))
@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_skips_all_seasons))
@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_rating_all_seasons))
@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_clans_all_seasons))
async def callback_cwl_all_seasons_list(
        callback_query: CallbackQuery, callback_data: CWLCallbackFactory, dm: DatabaseManager
) -> None:
    user_is_message_owner = await dm.is_user_message_owner(callback_query.message, callback_query.from_user)
    if not user_is_message_owner and not callback_data.update:
        await callback_query.answer('Эта кнопка не работает для вас')
    else:
        text, parse_mode, reply_markup = await cwl_seasons_list(dm, callback_data)
        with suppress(TelegramBadRequest):
            await callback_query.message.edit_text(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
        if callback_data.update:
            await callback_query.answer('Сообщение обновлено')
        else:
            await callback_query.answer()


@router.message(Command('cwl_rating'))
async def command_cwl_rating(message: Message, dm: DatabaseManager) -> None:
    text, parse_mode, reply_markup = await cwl_rating_list(dm, None)
    reply_from_bot = await message.reply(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
    await dm.dump_message_owner(reply_from_bot, message.from_user)


@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_rating_list))
async def callback_cwl_rating_list(
        callback_query: CallbackQuery, callback_data: CWLCallbackFactory, dm: DatabaseManager
) -> None:
    user_is_message_owner = await dm.is_user_message_owner(callback_query.message, callback_query.from_user)
    if not user_is_message_owner and not callback_data.update:
        await callback_query.answer('Эта кнопка не работает для вас')
    else:
        text, parse_mode, reply_markup = await cwl_rating_list(dm, callback_data)
        with suppress(TelegramBadRequest):
            await callback_query.message.edit_text(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
        if callback_data.update:
            await callback_query.answer('Сообщение обновлено')
        else:
            await callback_query.answer()


@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_rating_choose))
async def callback_cwl_rating_choose(
        callback_query: CallbackQuery, callback_data: CWLCallbackFactory, dm: DatabaseManager
) -> None:
    user_is_message_owner = await dm.is_user_message_owner(callback_query.message, callback_query.from_user)
    if not user_is_message_owner and not callback_data.update:
        await callback_query.answer('Эта кнопка не работает для вас')
    else:
        text, parse_mode, reply_markup = await cwl_rating_choose(dm, callback_data)
        with suppress(TelegramBadRequest):
            await callback_query.message.edit_text(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
        if callback_data.update:
            await callback_query.answer('Сообщение обновлено')
        else:
            await callback_query.answer()


@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_rating_details))
async def callback_cwl_rating_details(
        callback_query: CallbackQuery, callback_data: CWLCallbackFactory, dm: DatabaseManager
) -> None:
    user_is_message_owner = await dm.is_user_message_owner(callback_query.message, callback_query.from_user)
    if not user_is_message_owner and not callback_data.update:
        await callback_query.answer('Эта кнопка не работает для вас')
    else:
        text, parse_mode, reply_markup = await cwl_rating_details(dm, callback_data)
        with suppress(TelegramBadRequest):
            await callback_query.message.edit_text(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
        if callback_data.update:
            await callback_query.answer('Сообщение обновлено')
        else:
            await callback_query.answer()


@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_rating_rules))
async def callback_cwl_rating_rules(
        callback_query: CallbackQuery, callback_data: CWLCallbackFactory, dm: DatabaseManager
) -> None:
    user_is_message_owner = await dm.is_user_message_owner(callback_query.message, callback_query.from_user)
    if not user_is_message_owner and not callback_data.update:
        await callback_query.answer('Эта кнопка не работает для вас')
    else:
        text, parse_mode, reply_markup = await cwl_rating_rules(dm, callback_data)
        with suppress(TelegramBadRequest):
            await callback_query.message.edit_text(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
        if callback_data.update:
            await callback_query.answer('Сообщение обновлено')
        else:
            await callback_query.answer()


@router.message(Command('cwl_ping'))
async def command_cwl_ping(message: Message, dm: DatabaseManager) -> None:
    user_can_ping_group_members = await dm.can_user_ping_group_members(message.chat.id, message.from_user.id)
    if message.chat.type not in [ChatType.GROUP, ChatType.SUPERGROUP]:
        await message.reply(text=f'Эта команда работает только в группах')
    elif not user_can_ping_group_members:
        await message.reply(text=f'У вас нет прав на использование этой команды')
    else:
        chat_id = await dm.get_group_chat_id(message)
        text, parse_mode, reply_markup = await cwl_ping(dm, chat_id)
        await message.reply(text=text, parse_mode=parse_mode, reply_markup=reply_markup)


@router.message(Command('cwl_list'))
async def command_cwl_list(message: Message, dm: DatabaseManager) -> None:
    text, parse_mode, reply_markup = await cwl_list(dm, callback_data=None)
    reply_from_bot = await message.reply(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
    await dm.dump_message_owner(reply_from_bot, message.from_user)


@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_list))
async def callback_cwl_list(
        callback_query: CallbackQuery, callback_data: CWLCallbackFactory, dm: DatabaseManager
) -> None:
    user_is_message_owner = await dm.is_user_message_owner(callback_query.message, callback_query.from_user)
    if not user_is_message_owner and not callback_data.update:
        await callback_query.answer('Эта кнопка не работает для вас')
    else:
        text, parse_mode, reply_markup = await cwl_list(dm, callback_data)
        with suppress(TelegramBadRequest):
            await callback_query.message.edit_text(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
        if callback_data.update:
            await callback_query.answer('Сообщение обновлено')
        else:
            await callback_query.answer()


@router.message(Command('cwl_clans'))
async def command_cwl_clans(message: Message, dm: DatabaseManager) -> None:
    text, parse_mode, reply_markup = await cwl_clans(dm, None)
    reply_from_bot = await message.reply(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
    await dm.dump_message_owner(reply_from_bot, message.from_user)


@router.callback_query(CWLCallbackFactory.filter(F.output_view == OutputView.cwl_clans))
async def callback_cwl_clans(
        callback_query: CallbackQuery, callback_data: CWLCallbackFactory, dm: DatabaseManager
) -> None:
    user_is_message_owner = await dm.is_user_message_owner(callback_query.message, callback_query.from_user)
    if not user_is_message_owner and not callback_data.update:
        await callback_query.answer('Эта кнопка не работает для вас')
    else:
        text, parse_mode, reply_markup = await cwl_clans(dm, callback_data)
        with suppress(TelegramBadRequest):
            await callback_query.message.edit_text(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
        if callback_data.update:
            await callback_query.answer('Сообщение обновлено')
        else:
            await callback_query.answer()


CWL_WIN_BONUS_STARS = 10


class CWLTableView(IntEnum):
    group = auto()
    rounds = auto()
    clan = auto()
    choose_clan = auto()
    clan_record = auto()
    all_seasons = auto()


class CWLTableCallbackFactory(CallbackData, prefix='cwlt'):
    view: CWLTableView
    update: bool = False
    season: Optional[str] = None
    clan_tag: Optional[str] = None
    back_view: Optional[CWLTableView] = None
    page: Optional[int] = None


@dataclass
class CWLTableClanStats:
    tag: str
    name: str
    war_stars: int = 0
    bonus_stars: int = 0
    destruction: int = 0
    wins: int = 0
    losses: int = 0
    draws: int = 0

    @property
    def total_stars(self) -> int:
        return self.war_stars + self.bonus_stars


@dataclass
class CWLTablePlayerStats:
    tag: str
    name: str
    stars: int = 0
    destruction: int = 0
    attacks_used: int = 0
    attacks_possible: int = 0


def assign_competition_ranks(items: list, key_fn) -> list[tuple[int, object]]:
    ranked = []
    prev_key = None
    current_rank = 0
    for idx, item in enumerate(items, start=1):
        key = key_fn(item)
        if key != prev_key:
            current_rank = idx
            prev_key = key
        ranked.append((current_rank, item))
    return ranked


def cwl_war_side_destruction(side: dict, other_side: dict, team_size: int) -> int:
    other_members = other_side.get('members')
    if other_members:
        return sum(
            member['bestOpponentAttack']['destructionPercentage']
            for member in other_members
            if member.get('bestOpponentAttack') is not None
        )
    return round(side.get('destructionPercentage', 0.0) * team_size)


def cwl_war_outcome(war: dict) -> Optional[str]:
    if war.get('state') != 'warEnded':
        return None
    team_size = war.get('teamSize', 0)
    clan_side = war['clan']
    opp_side = war['opponent']
    clan_score = (clan_side.get('stars', 0), cwl_war_side_destruction(clan_side, opp_side, team_size))
    opp_score = (opp_side.get('stars', 0), cwl_war_side_destruction(opp_side, clan_side, team_size))
    if clan_score > opp_score:
        return 'clan'
    if opp_score > clan_score:
        return 'opponent'
    return 'draw'


def compute_cwl_group_standings(
        cwl_group: Optional[dict], all_wars: list[tuple[int, str, dict]]
) -> list[tuple[int, CWLTableClanStats]]:
    clans: dict[str, CWLTableClanStats] = {}
    if cwl_group is not None:
        for clan in cwl_group.get('clans', []):
            clans[clan['tag']] = CWLTableClanStats(tag=clan['tag'], name=clan['name'])
    for _, _, war in all_wars:
        for side_key in ('clan', 'opponent'):
            side = war.get(side_key)
            if side is None:
                continue
            tag = side['tag']
            if tag not in clans:
                clans[tag] = CWLTableClanStats(tag=tag, name=side['name'])
            elif side.get('name'):
                clans[tag].name = side['name']
    for _, _, war in all_wars:
        state = war.get('state')
        if state not in ('inWar', 'warEnded'):
            continue
        team_size = war.get('teamSize', 0)
        clan_side = war['clan']
        opp_side = war['opponent']
        clan_stats = clans[clan_side['tag']]
        opp_stats = clans[opp_side['tag']]
        clan_stats.war_stars += clan_side.get('stars', 0)
        opp_stats.war_stars += opp_side.get('stars', 0)
        clan_stats.destruction += cwl_war_side_destruction(clan_side, opp_side, team_size)
        opp_stats.destruction += cwl_war_side_destruction(opp_side, clan_side, team_size)
        if state == 'warEnded':
            outcome = cwl_war_outcome(war)
            if outcome == 'clan':
                clan_stats.bonus_stars += CWL_WIN_BONUS_STARS
                clan_stats.wins += 1
                opp_stats.losses += 1
            elif outcome == 'opponent':
                opp_stats.bonus_stars += CWL_WIN_BONUS_STARS
                opp_stats.wins += 1
                clan_stats.losses += 1
            else:
                clan_stats.draws += 1
                opp_stats.draws += 1
    sorted_clans = sorted(
        clans.values(),
        key=lambda c: (-c.total_stars, -c.destruction, c.name.lower(), c.name)
    )
    return assign_competition_ranks(sorted_clans, lambda c: (c.total_stars, c.destruction))


def compute_cwl_round_progress(
        cwl_group: Optional[dict], all_wars: list[tuple[int, str, dict]]
) -> tuple[int, int]:
    if cwl_group is not None and cwl_group.get('rounds'):
        total_rounds = len(cwl_group['rounds'])
    elif all_wars:
        total_rounds = max(day for day, _, _ in all_wars) + 1
    else:
        total_rounds = 7
    in_war_days = [day for day, _, w in all_wars if w.get('state') == 'inWar']
    prep_days = [day for day, _, w in all_wars if w.get('state') == 'preparation']
    ended_days = [day for day, _, w in all_wars if w.get('state') == 'warEnded']
    if in_war_days:
        current_round = max(in_war_days) + 1
    elif prep_days:
        current_round = min(prep_days) + 1
    elif ended_days:
        current_round = max(ended_days) + 1
    else:
        current_round = 1
    total_rounds = max(total_rounds, current_round)
    return current_round, total_rounds


def compute_cwl_clan_players(
        cwl_group: Optional[dict], all_wars: list[tuple[int, str, dict]], target_clan_tag: str
) -> list[tuple[int, CWLTablePlayerStats]]:
    players: dict[str, CWLTablePlayerStats] = {}
    if cwl_group is not None:
        for clan in cwl_group.get('clans', []):
            if clan['tag'] == target_clan_tag:
                for member in clan.get('members', []):
                    players[member['tag']] = CWLTablePlayerStats(tag=member['tag'], name=member['name'])
                break
    for _, _, war in all_wars:
        if war['clan']['tag'] == target_clan_tag:
            side = war['clan']
        elif war['opponent']['tag'] == target_clan_tag:
            side = war['opponent']
        else:
            continue
        for member in side.get('members', []):
            if member['tag'] not in players:
                players[member['tag']] = CWLTablePlayerStats(tag=member['tag'], name=member['name'])
            elif member.get('name'):
                players[member['tag']].name = member['name']
        if war.get('state') not in ('inWar', 'warEnded'):
            continue
        war_attacks = []
        for member in side.get('members', []):
            players[member['tag']].attacks_possible += 1
            for attack in member.get('attacks', []):
                war_attacks.append((attack['order'], member['tag'], attack))
        war_attacks.sort(key=lambda item: item[0])
        best_stars_by_defender: dict[str, int] = {}
        for _, attacker_tag, attack in war_attacks:
            defender_tag = attack['defenderTag']
            prev_stars = best_stars_by_defender.get(defender_tag, 0)
            new_stars = max(0, attack['stars'] - prev_stars)
            if attack['stars'] > prev_stars:
                best_stars_by_defender[defender_tag] = attack['stars']
            players[attacker_tag].stars += new_stars
            players[attacker_tag].destruction += attack['destructionPercentage']
            players[attacker_tag].attacks_used += 1
    sorted_players = sorted(
        players.values(),
        key=lambda p: (-p.stars, -p.destruction, -p.attacks_used, p.attacks_possible, p.name.lower(), p.name)
    )
    return assign_competition_ranks(sorted_players, lambda p: (p.stars, p.destruction))


def _wins_accusative_in_russian(wins: int) -> str:
    if 11 <= wins % 100 <= 19:
        return f'{wins} побед'
    if wins % 10 == 1:
        return f'{wins} победу'
    if 2 <= wins % 10 <= 4:
        return f'{wins} победы'
    return f'{wins} побед'


def _format_cwl_clan_name(dm: DatabaseManager, tag: str, name: str) -> str:
    escaped = dm.of.to_html(name)
    return f'<b>{escaped}</b>' if tag == dm.clan_tag else escaped


async def resolve_cwl_table_season(
        dm: DatabaseManager, callback_data: Optional[CWLTableCallbackFactory]
) -> tuple[Optional[str], list[str], Optional[str]]:
    seasons = await dm.load_clan_war_league_seasons()
    latest_group_season, _ = await dm.load_clan_war_league()
    if latest_group_season is not None and latest_group_season not in seasons:
        seasons = sorted(seasons + [latest_group_season])
    selected_season = callback_data.season if callback_data is not None else None
    if selected_season is not None:
        return selected_season, seasons, selected_season
    return (seasons[-1] if seasons else None), seasons, None


async def load_cwl_table_data(
        dm: DatabaseManager, cwl_season: Optional[str]
) -> tuple[Optional[dict], list[tuple[int, str, dict]]]:
    if cwl_season is None:
        return None, []
    _, cwl_group = await dm.load_clan_war_league(cwl_season)
    all_wars = await dm.load_clan_war_league_all_wars(cwl_season)
    return cwl_group, all_wars


def build_cwl_table_season_nav_row(
        dm: DatabaseManager,
        target_view: CWLTableView,
        cwl_season: Optional[str],
        seasons: list[str],
        selected_season: Optional[str]
) -> list[InlineKeyboardButton]:
    if not seasons:
        return []
    nav_row = []
    season_index = seasons.index(cwl_season) if cwl_season in seasons else None
    if season_index is not None and season_index > 0:
        prev_season = seasons[season_index - 1]
        nav_row.append(InlineKeyboardButton(
            text=f'⬅️ {dm.of.short_season(prev_season, is_double_cwl_month(prev_season, seasons))}',
            callback_data=CWLTableCallbackFactory(
                view=target_view,
                season=prev_season
            ).pack()
        ))
    if season_index is not None and season_index < len(seasons) - 1:
        next_season = seasons[season_index + 1]
        nav_row.append(InlineKeyboardButton(
            text=f'➡️ {dm.of.short_season(next_season, is_double_cwl_month(next_season, seasons))}',
            callback_data=CWLTableCallbackFactory(
                view=target_view,
                season=next_season
            ).pack()
        ))
    nav_row.append(InlineKeyboardButton(
        text='🧾 Все сезоны',
        callback_data=CWLTableCallbackFactory(
            view=CWLTableView.all_seasons,
            season=selected_season,
            back_view=target_view
        ).pack()
    ))
    return nav_row


async def cwl_table_group(
        dm: DatabaseManager, callback_data: Optional[CWLTableCallbackFactory]
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    cwl_season, seasons, selected_season = await resolve_cwl_table_season(dm, callback_data)
    cwl_group, all_wars = await load_cwl_table_data(dm, cwl_season)
    text = (
        f'<b>🏆 Таблица ЛВК (группа)</b>\n'
        f'\n'
    )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLTableCallbackFactory(
            view=CWLTableView.group, update=True, season=selected_season
        ).pack()
    )
    season_nav_row = build_cwl_table_season_nav_row(
        dm, CWLTableView.group, cwl_season, seasons, selected_season
    )
    if cwl_season is None or (cwl_group is None and not all_wars):
        text += 'Информация об ЛВК отсутствует\n'
        button_rows = [[update_button]]
        if season_nav_row:
            button_rows.append(season_nav_row)
        return text, ParseMode.HTML, InlineKeyboardMarkup(inline_keyboard=button_rows)
    show_half = is_double_cwl_month(cwl_season, seasons)
    current_round, total_rounds = compute_cwl_round_progress(cwl_group, all_wars)
    standings = compute_cwl_group_standings(cwl_group, all_wars)
    text += (
        f'Сезон: {dm.of.season(cwl_season, show_half)}\n'
        f'Раунд: {current_round} / {total_rounds}\n'
        f'\n'
    )
    if standings:
        for rank, clan in standings:
            text += (
                f'{rank}. {_format_cwl_clan_name(dm, clan.tag, clan.name)}: '
                f'{dm.of.separate_thousands(clan.total_stars)} ⭐, '
                f'{dm.of.separate_thousands(clan.destruction)}%\n'
            )
    else:
        text += 'Список пуст\n'
    rounds_button = InlineKeyboardButton(
        text='⚔️ Раунды',
        callback_data=CWLTableCallbackFactory(view=CWLTableView.rounds, season=selected_season).pack()
    )
    clan_button = InlineKeyboardButton(
        text='🪖 Клан',
        callback_data=CWLTableCallbackFactory(view=CWLTableView.clan, season=selected_season).pack()
    )
    button_rows = [[rounds_button, clan_button]]
    action_row = []
    if standings:
        action_row.append(InlineKeyboardButton(
            text='📋 Подробнее',
            callback_data=CWLTableCallbackFactory(view=CWLTableView.choose_clan, season=selected_season).pack()
        ))
    action_row.append(update_button)
    button_rows.append(action_row)
    if season_nav_row:
        button_rows.append(season_nav_row)
    return text, ParseMode.HTML, InlineKeyboardMarkup(inline_keyboard=button_rows)


async def cwl_table_choose_clan(
        dm: DatabaseManager, callback_data: CWLTableCallbackFactory
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    cwl_season, seasons, selected_season = await resolve_cwl_table_season(dm, callback_data)
    cwl_group, all_wars = await load_cwl_table_data(dm, cwl_season)
    text = (
        f'<b>🏆 Таблица ЛВК (выбор клана)</b>\n'
        f'\n'
    )
    back_button = InlineKeyboardButton(
        text='⬅️ Назад',
        callback_data=CWLTableCallbackFactory(view=CWLTableView.group, season=selected_season).pack()
    )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLTableCallbackFactory(
            view=CWLTableView.choose_clan, update=True, season=selected_season
        ).pack()
    )
    if cwl_season is None or (cwl_group is None and not all_wars):
        text += 'Информация об ЛВК отсутствует\n'
        return text, ParseMode.HTML, InlineKeyboardMarkup(inline_keyboard=[[back_button, update_button]])
    show_half = is_double_cwl_month(cwl_season, seasons)
    standings = compute_cwl_group_standings(cwl_group, all_wars)
    text += (
        f'Сезон: {dm.of.season(cwl_season, show_half)}\n'
        f'\n'
        f'Выберите клан:\n'
    )
    button_rows = [
        [InlineKeyboardButton(
            text=f'{rank}. {dm.of.bidi_isolate(clan.name)}: {dm.of.separate_thousands(clan.total_stars)} ⭐',
            callback_data=CWLTableCallbackFactory(
                view=CWLTableView.clan_record,
                season=selected_season,
                clan_tag=clan.tag
            ).pack()
        )]
        for rank, clan in standings
    ]
    button_rows.append([back_button, update_button])
    return text, ParseMode.HTML, InlineKeyboardMarkup(inline_keyboard=button_rows)


async def cwl_table_clan_record(
        dm: DatabaseManager, callback_data: CWLTableCallbackFactory
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    cwl_season, seasons, selected_season = await resolve_cwl_table_season(dm, callback_data)
    cwl_group, all_wars = await load_cwl_table_data(dm, cwl_season)
    target_clan_tag = callback_data.clan_tag or dm.clan_tag
    text = (
        f'<b>🏆 Таблица ЛВК (история клана)</b>\n'
        f'\n'
    )
    choose_clan_button = InlineKeyboardButton(
        text='⬅️ К выбору клана',
        callback_data=CWLTableCallbackFactory(view=CWLTableView.choose_clan, season=selected_season).pack()
    )
    group_button = InlineKeyboardButton(
        text='📋 Группа',
        callback_data=CWLTableCallbackFactory(view=CWLTableView.group, season=selected_season).pack()
    )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLTableCallbackFactory(
            view=CWLTableView.clan_record, update=True, season=selected_season, clan_tag=target_clan_tag
        ).pack()
    )
    if cwl_season is None or (cwl_group is None and not all_wars):
        text += 'Информация об ЛВК отсутствует\n'
        return text, ParseMode.HTML, InlineKeyboardMarkup(inline_keyboard=[[group_button, update_button]])
    standings = compute_cwl_group_standings(cwl_group, all_wars)
    clan_entry = next(((rank, clan) for rank, clan in standings if clan.tag == target_clan_tag), None)
    if clan_entry is None:
        text += 'Информация о клане отсутствует\n'
        return text, ParseMode.HTML, InlineKeyboardMarkup(inline_keyboard=[[choose_clan_button, group_button]])
    rank, clan = clan_entry
    show_half = is_double_cwl_month(cwl_season, seasons)
    if clan.bonus_stars > 0:
        stars_line = (
            f'Звёзды: {dm.of.separate_thousands(clan.total_stars)} ⭐ '
            f'({dm.of.separate_thousands(clan.war_stars)} + '
            f'{dm.of.separate_thousands(clan.bonus_stars)} за {_wins_accusative_in_russian(clan.wins)})\n'
        )
    else:
        stars_line = f'Звёзды: {dm.of.separate_thousands(clan.total_stars)} ⭐\n'
    text += (
        f'Сезон: {dm.of.season(cwl_season, show_half)}\n'
        f'Клан: <b>{dm.of.to_html(clan.name)}</b>\n'
        f'Место: {rank}\n'
        f'{stars_line}'
        f'Разрушение: {dm.of.separate_thousands(clan.destruction)}%\n'
    )
    if clan.wins + clan.draws + clan.losses > 0:
        text += f'Матчи: {clan.wins} ✅, {clan.draws} 🟰, {clan.losses} ❌\n'
    text += '\n'
    clan_wars = []
    for day, _, war in all_wars:
        if war['clan']['tag'] == target_clan_tag:
            clan_wars.append((day, war['clan'], war['opponent'], war))
        elif war['opponent']['tag'] == target_clan_tag:
            clan_wars.append((day, war['opponent'], war['clan'], war))
    clan_wars.sort(key=lambda item: item[0])
    if clan_wars:
        for day, my_side, opp_side, war in clan_wars:
            state = war.get('state')
            opp_name_html = _format_cwl_clan_name(dm, opp_side['tag'], opp_side['name'])
            if state == 'preparation':
                text += f'{day + 1}. ⚙️ vs {opp_name_html} (подготовка)\n\n'
                continue
            outcome = cwl_war_outcome(war)
            if state == 'warEnded':
                my_side_key = 'clan' if war['clan']['tag'] == target_clan_tag else 'opponent'
                if outcome == my_side_key:
                    emoji = '✅'
                    bonus_suffix = f' (+{CWL_WIN_BONUS_STARS} ⭐)'
                elif outcome == 'draw':
                    emoji = '🟰'
                    bonus_suffix = ''
                else:
                    emoji = '❌'
                    bonus_suffix = ''
            else:
                emoji = '🗡'
                bonus_suffix = ''
            text += (
                f'{day + 1}. {emoji} vs {opp_name_html}{bonus_suffix}\n'
                f'{my_side.get("stars", 0)} ⭐ ({my_side.get("attacks", 0)} 🗡, '
                f'{format(my_side.get("destructionPercentage", 0.0), ".2f")}%) — '
                f'{opp_side.get("stars", 0)} ⭐ ({opp_side.get("attacks", 0)} 🗡, '
                f'{format(opp_side.get("destructionPercentage", 0.0), ".2f")}%)\n\n'
            )
        text = text.rstrip('\n') + '\n'
    else:
        text += 'Войны ещё не начались\n'
    members_button = InlineKeyboardButton(
        text='🪖 Участники',
        callback_data=CWLTableCallbackFactory(
            view=CWLTableView.clan,
            season=selected_season,
            clan_tag=target_clan_tag,
            back_view=CWLTableView.clan_record
        ).pack()
    )
    button_rows = [
        [members_button, update_button],
        [choose_clan_button, group_button]
    ]
    return text, ParseMode.HTML, InlineKeyboardMarkup(inline_keyboard=button_rows)


async def cwl_table_rounds(
        dm: DatabaseManager, callback_data: CWLTableCallbackFactory
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    cwl_season, seasons, selected_season = await resolve_cwl_table_season(dm, callback_data)
    cwl_group, all_wars = await load_cwl_table_data(dm, cwl_season)
    text = (
        f'<b>🏆 Таблица ЛВК (раунды)</b>\n'
        f'\n'
    )
    group_button = InlineKeyboardButton(
        text='📋 Группа',
        callback_data=CWLTableCallbackFactory(view=CWLTableView.group, season=selected_season).pack()
    )
    clan_button = InlineKeyboardButton(
        text='🪖 Клан',
        callback_data=CWLTableCallbackFactory(view=CWLTableView.clan, season=selected_season).pack()
    )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLTableCallbackFactory(
            view=CWLTableView.rounds, update=True, season=selected_season
        ).pack()
    )
    season_nav_row = build_cwl_table_season_nav_row(
        dm, CWLTableView.rounds, cwl_season, seasons, selected_season
    )
    if cwl_season is None or (cwl_group is None and not all_wars):
        text += 'Информация об ЛВК отсутствует\n'
        button_rows = [[update_button]]
        if season_nav_row:
            button_rows.append(season_nav_row)
        return text, ParseMode.HTML, InlineKeyboardMarkup(inline_keyboard=button_rows)
    show_half = is_double_cwl_month(cwl_season, seasons)
    current_round, total_rounds = compute_cwl_round_progress(cwl_group, all_wars)
    text += (
        f'Сезон: {dm.of.season(cwl_season, show_half)}\n'
        f'Раунд: {current_round} / {total_rounds}\n'
        f'\n'
    )
    wars_by_day: dict[int, list[tuple[str, dict]]] = {}
    for day, war_tag, war in all_wars:
        wars_by_day.setdefault(day, []).append((war_tag, war))
    group_rounds = cwl_group.get('rounds', []) if cwl_group is not None else []
    if wars_by_day:
        for day in sorted(wars_by_day):
            round_wars = wars_by_day[day]
            war_tag_order = (
                {tag: idx for idx, tag in enumerate(group_rounds[day].get('warTags', []))}
                if day < len(group_rounds) else {}
            )
            round_wars.sort(key=lambda item: (
                0 if dm.clan_tag in (item[1]['clan']['tag'], item[1]['opponent']['tag']) else 1,
                war_tag_order.get(item[0], len(war_tag_order)),
                item[0]
            ))
            states = {war.get('state') for _, war in round_wars}
            if states == {'warEnded'}:
                status_label = ' (завершён)'
            elif 'inWar' in states:
                status_label = ' (идёт война)'
            elif 'preparation' in states:
                status_label = ' (подготовка)'
            else:
                status_label = ''
            text += f'<b>Раунд {day + 1}</b>{status_label}\n'
            for _, war in round_wars:
                if war['opponent']['tag'] == dm.clan_tag:
                    left, right = war['opponent'], war['clan']
                    left_key, right_key = 'opponent', 'clan'
                else:
                    left, right = war['clan'], war['opponent']
                    left_key, right_key = 'clan', 'opponent'
                left_html = _format_cwl_clan_name(dm, left['tag'], left['name'])
                right_html = _format_cwl_clan_name(dm, right['tag'], right['name'])
                state = war.get('state')
                if state == 'preparation':
                    text += f'⚙️ {left_html} vs {right_html}\n'
                    continue
                left_stars = left.get('stars', 0)
                right_stars = right.get('stars', 0)
                left_attacks = left.get('attacks', 0)
                right_attacks = right.get('attacks', 0)
                if state == 'warEnded':
                    outcome = cwl_war_outcome(war)
                    show_pct = (left_stars == right_stars and outcome != 'draw')
                    if show_pct:
                        left_score = (
                            f'{left_stars} ⭐ ({format(left.get("destructionPercentage", 0.0), ".2f")}%, '
                            f'{left_attacks} 🗡)'
                        )
                        right_score = (
                            f'{right_stars} ⭐ ({format(right.get("destructionPercentage", 0.0), ".2f")}%, '
                            f'{right_attacks} 🗡)'
                        )
                    else:
                        left_score = f'{left_stars} ⭐ ({left_attacks} 🗡)'
                        right_score = f'{right_stars} ⭐ ({right_attacks} 🗡)'
                    if outcome == left_key:
                        text += f'🏆 {left_html} {left_score} — {right_score} {right_html}\n'
                    elif outcome == right_key:
                        text += f'{left_html} {left_score} — {right_score} {right_html} 🏆\n'
                    else:
                        text += f'🟰 {left_html} {left_score} — {right_score} {right_html}\n'
                else:
                    text += (
                        f'🗡 {left_html} {left_stars} ⭐ ({left_attacks} 🗡) — '
                        f'{right_stars} ⭐ ({right_attacks} 🗡) {right_html}\n'
                    )
            text += '\n'
        text = text.rstrip('\n') + '\n'
    else:
        text += 'Раунды ещё не начались\n'
    button_rows = [[group_button, clan_button], [update_button]]
    if season_nav_row:
        button_rows.append(season_nav_row)
    return text, ParseMode.HTML, InlineKeyboardMarkup(inline_keyboard=button_rows)


async def cwl_table_clan(
        dm: DatabaseManager, callback_data: CWLTableCallbackFactory
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    cwl_season, seasons, selected_season = await resolve_cwl_table_season(dm, callback_data)
    cwl_group, all_wars = await load_cwl_table_data(dm, cwl_season)
    from_record = callback_data.back_view == CWLTableView.clan_record and callback_data.clan_tag is not None
    target_clan_tag = callback_data.clan_tag if from_record else dm.clan_tag
    text = (
        f'<b>🏆 Таблица ЛВК (клан)</b>\n'
        f'\n'
    )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLTableCallbackFactory(
            view=CWLTableView.clan,
            update=True,
            season=selected_season,
            clan_tag=target_clan_tag if from_record else None,
            back_view=CWLTableView.clan_record if from_record else None
        ).pack()
    )
    if from_record:
        button_rows = [
            [
                InlineKeyboardButton(
                    text='⬅️ К истории клана',
                    callback_data=CWLTableCallbackFactory(
                        view=CWLTableView.clan_record, season=selected_season, clan_tag=target_clan_tag
                    ).pack()
                ),
                InlineKeyboardButton(
                    text='📋 Группа',
                    callback_data=CWLTableCallbackFactory(view=CWLTableView.group, season=selected_season).pack()
                )
            ],
            [update_button]
        ]
    else:
        group_button = InlineKeyboardButton(
            text='📋 Группа',
            callback_data=CWLTableCallbackFactory(view=CWLTableView.group, season=selected_season).pack()
        )
        rounds_button = InlineKeyboardButton(
            text='⚔️ Раунды',
            callback_data=CWLTableCallbackFactory(view=CWLTableView.rounds, season=selected_season).pack()
        )
        button_rows = [[group_button, rounds_button], [update_button]]
        season_nav_row = build_cwl_table_season_nav_row(
            dm, CWLTableView.clan, cwl_season, seasons, selected_season
        )
        if season_nav_row:
            button_rows.append(season_nav_row)
    keyboard = InlineKeyboardMarkup(inline_keyboard=button_rows)
    if cwl_season is None or (cwl_group is None and not all_wars):
        text += 'Информация об ЛВК отсутствует\n'
        return text, ParseMode.HTML, keyboard
    clan_name = None
    if cwl_group is not None:
        for clan in cwl_group.get('clans', []):
            if clan['tag'] == target_clan_tag:
                clan_name = clan['name']
                break
    if clan_name is None:
        for _, _, war in all_wars:
            if war['clan']['tag'] == target_clan_tag:
                clan_name = war['clan']['name']
                break
            if war['opponent']['tag'] == target_clan_tag:
                clan_name = war['opponent']['name']
                break
    if clan_name is None:
        clan_name = dm.clan_name if target_clan_tag == dm.clan_tag else target_clan_tag
    show_half = is_double_cwl_month(cwl_season, seasons)
    ranked_players = compute_cwl_clan_players(cwl_group, all_wars, target_clan_tag)
    text += (
        f'Сезон: {dm.of.season(cwl_season, show_half)}\n'
        f'Клан: <b>{dm.of.to_html(clan_name)}</b>\n'
        f'\n'
    )
    if ranked_players:
        for rank, player in ranked_players:
            text += (
                f'{rank}. {dm.of.to_html(player.name)}: '
                f'{player.stars} ⭐, '
                f'{dm.of.separate_thousands(player.destruction)}%, '
                f'{player.attacks_used}/{player.attacks_possible} 🗡\n'
            )
    else:
        text += 'Список пуст\n'
    return text, ParseMode.HTML, keyboard


async def cwl_table_seasons_list(
        dm: DatabaseManager, callback_data: CWLTableCallbackFactory
) -> tuple[str, ParseMode, Optional[InlineKeyboardMarkup]]:
    target_view = callback_data.back_view or CWLTableView.group
    _, seasons, _ = await resolve_cwl_table_season(dm, callback_data)
    seasons_desc = list(reversed(seasons))
    total = len(seasons_desc)
    total_pages = max(1, (total + CWL_PAGE_SIZE - 1) // CWL_PAGE_SIZE)
    if callback_data.page is not None:
        page = callback_data.page
    elif callback_data.season is not None and callback_data.season in seasons_desc:
        page = seasons_desc.index(callback_data.season) // CWL_PAGE_SIZE
    else:
        page = 0
    page = max(0, min(page, total_pages - 1))
    page_seasons = seasons_desc[page * CWL_PAGE_SIZE:(page + 1) * CWL_PAGE_SIZE]
    if total == 0:
        text = (
            f'<b>🏆 Таблица ЛВК</b>\n'
            f'\n'
            f'Информация об ЛВК отсутствует\n'
        )
    elif total_pages > 1:
        text = (
            f'<b>🏆 Таблица ЛВК</b>\n'
            f'\n'
            f'Выберите сезон (стр. {page + 1} / {total_pages}):\n'
        )
    else:
        text = (
            f'<b>🏆 Таблица ЛВК</b>\n'
            f'\n'
            f'Выберите сезон:\n'
        )
    button_rows = [[InlineKeyboardButton(
        text=dm.of.season(season, is_double_cwl_month(season, seasons)).capitalize(),
        callback_data=CWLTableCallbackFactory(
            view=target_view,
            season=season
        ).pack()
    )] for season in page_seasons]
    if total_pages > 1:
        pagination_row = []
        if page > 0:
            pagination_row.append(InlineKeyboardButton(
                text=f'⬅️ Стр. {page}',
                callback_data=CWLTableCallbackFactory(
                    view=CWLTableView.all_seasons,
                    season=callback_data.season,
                    back_view=target_view,
                    page=page - 1
                ).pack()
            ))
        if page < total_pages - 1:
            pagination_row.append(InlineKeyboardButton(
                text=f'➡️ Стр. {page + 2}',
                callback_data=CWLTableCallbackFactory(
                    view=CWLTableView.all_seasons,
                    season=callback_data.season,
                    back_view=target_view,
                    page=page + 1
                ).pack()
            ))
        button_rows.append(pagination_row)
    back_button = InlineKeyboardButton(
        text='⬅️ Назад',
        callback_data=CWLTableCallbackFactory(
            view=target_view,
            season=callback_data.season
        ).pack()
    )
    update_button = InlineKeyboardButton(
        text='🔄 Обновить',
        callback_data=CWLTableCallbackFactory(
            view=CWLTableView.all_seasons,
            update=True,
            season=callback_data.season,
            back_view=target_view,
            page=page
        ).pack()
    )
    button_rows.append([back_button, update_button])
    return text, ParseMode.HTML, InlineKeyboardMarkup(inline_keyboard=button_rows)


@router.message(Command('cwl_table'))
async def command_cwl_table(message: Message, dm: DatabaseManager) -> None:
    text, parse_mode, reply_markup = await cwl_table_group(dm, None)
    reply_from_bot = await message.reply(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
    await dm.dump_message_owner(reply_from_bot, message.from_user)


@router.callback_query(CWLTableCallbackFactory.filter())
async def callback_cwl_table(
        callback_query: CallbackQuery, callback_data: CWLTableCallbackFactory, dm: DatabaseManager
) -> None:
    user_is_message_owner = await dm.is_user_message_owner(callback_query.message, callback_query.from_user)
    if not user_is_message_owner and not callback_data.update:
        await callback_query.answer('Эта кнопка не работает для вас')
        return
    view_handlers = {
        CWLTableView.group: cwl_table_group,
        CWLTableView.rounds: cwl_table_rounds,
        CWLTableView.clan: cwl_table_clan,
        CWLTableView.choose_clan: cwl_table_choose_clan,
        CWLTableView.clan_record: cwl_table_clan_record,
        CWLTableView.all_seasons: cwl_table_seasons_list
    }
    text, parse_mode, reply_markup = await view_handlers[callback_data.view](dm, callback_data)
    with suppress(TelegramBadRequest):
        await callback_query.message.edit_text(text=text, parse_mode=parse_mode, reply_markup=reply_markup)
    if callback_data.update:
        await callback_query.answer('Сообщение обновлено')
    else:
        await callback_query.answer()

