import calendar
import unicodedata
from datetime import datetime, timedelta, UTC
from enum import auto, IntEnum
from typing import Optional

from asyncpg import Record

from config import config
from entities.game_entities import HeroEquipment, Hero


class Event(IntEnum):
    CW = auto()
    RW = auto()
    CWL = auto()
    CWLW = auto()
    CG = auto()
    TR = auto()
    LR = auto()
    SE = auto()


BIDI_ISOLATED_CLASSES = {'R', 'AL', 'RLE', 'RLO', 'LRE', 'LRO', 'RLI', 'LRI', 'FSI'}


class OutputFormatter:
    # Player names that Telegram turns into links (like "ard.man"), cached from the non_clickable_player_name table
    non_clickable_names: frozenset[str] = frozenset()

    def __init__(self, utc_to_local_hours: Optional[timedelta] = timedelta(hours=3)):
        self.utc_to_local_hours = utc_to_local_hours

    @staticmethod
    def bidi_isolate(text: str) -> str:
        # Right-to-left letters (Arabic, Hebrew) in a name reorder the neighbouring numbers and signs of the whole line.
        # Unicode isolates (FSI ... PDI) keep such a name as one block: inside it is read right to left as usual,
        # outside the line is laid out as if the name were not there; PDI also ends direction overrides from the name.
        # Telegram Desktop ignores isolates when it picks the direction of a line, so a line such as "1. <name>: 2 / 2"
        # would still be right aligned and reversed; the left-to-right mark (LRM) before the name keeps it left to right
        if any(unicodedata.bidirectional(char) in BIDI_ISOLATED_CLASSES for char in text):
            return f'\u200e\u2068{text}\u2069'
        return text

    @staticmethod
    def to_html(text: str) -> str:
        html_text = OutputFormatter.bidi_isolate(text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
        if text in OutputFormatter.non_clickable_names:
            return f'<code>{html_text}</code>'
        return html_text

    @staticmethod
    def utc_now() -> datetime:
        return datetime.now(UTC).replace(tzinfo=None)

    @staticmethod
    def to_datetime(datetime_data: str) -> datetime:
        return datetime.strptime(datetime_data, '%Y%m%dT%H%M%S.%fZ')

    @staticmethod
    def from_datetime(dt: datetime) -> str:
        return datetime.strftime(dt, '%Y%m%dT%H%M%S.%fZ')

    @staticmethod
    def full_dedent(text: str) -> str:
        return '\n'.join(map(str.lstrip, text.split('\n')))

    @staticmethod
    def season(season_data: str, show_half: bool) -> str:
        month_in_russian = {
            '01': 'январь',
            '02': 'февраль',
            '03': 'март',
            '04': 'апрель',
            '05': 'май',
            '06': 'июнь',
            '07': 'июль',
            '08': 'август',
            '09': 'сентябрь',
            '10': 'октябрь',
            '11': 'ноябрь',
            '12': 'декабрь'
        }
        if len(season_data.split('-')) == 3 and show_half:
            year, month, day = season_data.split('-')
            if int(day) < 15:
                return f'{month_in_russian[month]} {year} (1-я половина)'
            else:
                return f'{month_in_russian[month]} {year} (2-я половина)'
        else:
            year, month, *_ = season_data.split('-')
            return f'{month_in_russian[month]} {year}'

    @staticmethod
    def short_season(season_data: str, show_half: bool) -> str:
        month_in_russian = {
            '01': 'Январь',
            '02': 'Февраль',
            '03': 'Март',
            '04': 'Апрель',
            '05': 'Май',
            '06': 'Июнь',
            '07': 'Июль',
            '08': 'Август',
            '09': 'Сентябрь',
            '10': 'Октябрь',
            '11': 'Ноябрь',
            '12': 'Декабрь'
        }
        parts = season_data.split('-')
        year, month = parts[0], parts[1]
        if len(parts) == 3 and show_half:
            half = 1 if int(parts[2]) < 15 else 2
            return f'{month_in_russian[month]} {year} ({half})'
        return f'{month_in_russian[month]} {year}'

    @staticmethod
    def league_tier(league_tier: int) -> str:
        # Ranked leagues 1-33 go in groups of three, Legend III, II and I are above them
        legend_league_tiers = {34: 'Легендарная III', 35: 'Легендарная II', 36: 'Легендарная I'}
        league_groups = [
            'Скелет', 'Варвар', 'Лучница', 'Колдун', 'Валькирия', 'Ведьма',
            'Голем', 'П.Е.К.К.А', 'Титан', 'Дракон', 'Электродракон'
        ]
        if league_tier in legend_league_tiers:
            return legend_league_tiers[league_tier]
        elif 1 <= league_tier <= 3 * len(league_groups):
            return f'{league_groups[(league_tier - 1) // 3]} {league_tier}'
        elif league_tier == 0:
            return 'Без лиги'
        else:
            return f'Лига {league_tier}'

    @staticmethod
    def role(role_data: str) -> str:
        role_in_russian = {
            'leader': 'глава',
            'coLeader': 'соруководитель',
            'admin': 'старейшина',
            'member': 'участник'
        }
        return role_in_russian[role_data]

    @staticmethod
    def district(district_data: str) -> str:
        district_in_russian = {
            'Capital Peak': 'Столичный пик',
            'Barbarian Camp': 'Лагерь варваров',
            'Wizard Valley': 'Долина колдунов',
            'Balloon Lagoon': 'Лагуна шаров',
            'Builder\'s Workshop': 'Мастерская строителя',
            'Dragon Cliffs': 'Драконьи утесы',
            'Golem Quarry': 'Карьер големов',
            'Skeleton Park': 'Парк скелетов',
            'Goblin Mines': 'Гоблинские шахты'
        }
        return district_in_russian.get(district_data, district_data)

    @staticmethod
    def get_capital_gold_emoji() -> str:
        return f'<tg-emoji emoji-id="{config.capital_gold_emoji_id.get_secret_value()}">🟡</tg-emoji>'

    @staticmethod
    def get_raid_medal_emoji() -> str:
        return f'<tg-emoji emoji-id="{config.raid_medal_emoji_id.get_secret_value()}">⚪</tg-emoji>'

    @staticmethod
    def get_town_hall_emoji(town_hall_level: int) -> str:
        if town_hall_level <= len(config.town_hall_emoji_ids):
            return (
                f'<tg-emoji emoji-id="{config.town_hall_emoji_ids[town_hall_level - 1].get_secret_value()}">'
                f'🛖'
                f'</tg-emoji>'
            )
        else:
            return f'🛖'

    @staticmethod
    def get_builder_hall_emoji(builder_hall_level: int) -> str:
        if builder_hall_level <= len(config.builder_hall_emoji_ids):
            return (
                f'<tg-emoji emoji-id="{config.builder_hall_emoji_ids[builder_hall_level - 1].get_secret_value()}">'
                f'🛖</tg-emoji>'
            )
        else:
            return f'🛖'

    @staticmethod
    def get_barbarian_king_emoji() -> str:
        return (
            f'<tg-emoji emoji-id="{config.home_village_hero_emoji_ids[0].get_secret_value()}">🤴</tg-emoji>'
        )

    @staticmethod
    def get_archer_queen_emoji() -> str:
        return (
            f'<tg-emoji emoji-id="{config.home_village_hero_emoji_ids[1].get_secret_value()}">👸</tg-emoji>'
        )

    @staticmethod
    def get_minion_prince_emoji() -> str:
        return (
            f'<tg-emoji emoji-id="{config.home_village_hero_emoji_ids[2].get_secret_value()}">🦇</tg-emoji>'
        )

    @staticmethod
    def get_grand_warden_emoji() -> str:
        return (
            f'<tg-emoji emoji-id="{config.home_village_hero_emoji_ids[3].get_secret_value()}">👴</tg-emoji>'
        )

    @staticmethod
    def get_royal_champion_emoji() -> str:
        return (
            f'<tg-emoji emoji-id="{config.home_village_hero_emoji_ids[4].get_secret_value()}">🙍‍♀️</tg-emoji>'
        )

    @staticmethod
    def get_dragon_duke_emoji() -> str:
        return (
            f'<tg-emoji emoji-id="{config.home_village_hero_emoji_ids[5].get_secret_value()}">🐦‍🔥</tg-emoji>'
        )

    @staticmethod
    def get_player_info_with_emoji(
            town_hall_level: int,
            barbarian_king_level: Optional[int] = None,
            archer_queen_level: Optional[int] = None,
            minion_prince_level: Optional[int] = None,
            grand_warden_level: Optional[int] = None,
            royal_champion_level: Optional[int] = None,
            dragon_duke_level: Optional[int] = None
    ) -> str:
        text = f'🛖{town_hall_level}'
        if (barbarian_king_level or 0) > 0:
            text += f' 🤴{barbarian_king_level}'
        if (archer_queen_level or 0) > 0:
            text += f' 👸{archer_queen_level}'
        if (minion_prince_level or 0) > 0:
            text += f' 🦇{minion_prince_level}'
        if (grand_warden_level or 0) > 0:
            text += f' 👴{grand_warden_level}'
        if (royal_champion_level or 0) > 0:
            text += f' 🙍‍♀️{royal_champion_level}'
        if (dragon_duke_level or 0) > 0:
            text += f' 🐦‍🔥{dragon_duke_level}'
        return text

    def get_player_info_with_custom_emoji(
            self,
            town_hall_level: int,
            barbarian_king_level: Optional[int] = None,
            archer_queen_level: Optional[int] = None,
            minion_prince_level: Optional[int] = None,
            grand_warden_level: Optional[int] = None,
            royal_champion_level: Optional[int] = None,
            dragon_duke_level: Optional[int] = None
    ) -> str:
        text = f'{self.get_town_hall_emoji(town_hall_level)}{town_hall_level}'
        if (barbarian_king_level or 0) > 0:
            text += f' {self.get_barbarian_king_emoji()}{barbarian_king_level}'
        if (archer_queen_level or 0) > 0:
            text += f' {self.get_archer_queen_emoji()}{archer_queen_level}'
        if (minion_prince_level or 0) > 0:
            text += f' {self.get_minion_prince_emoji()}{minion_prince_level}'
        if (grand_warden_level or 0) > 0:
            text += f' {self.get_grand_warden_emoji()}{grand_warden_level}'
        if (royal_champion_level or 0) > 0:
            text += f' {self.get_royal_champion_emoji()}{royal_champion_level}'
        if (dragon_duke_level or 0) > 0:
            text += f' {self.get_dragon_duke_emoji()}{dragon_duke_level}'
        return text

    def short_datetime(self, datetime_data: datetime) -> str:
        dt_now = datetime.now(UTC) + self.utc_to_local_hours
        dt = datetime_data + self.utc_to_local_hours
        month_in_russian_genitive = {
            1: 'января',
            2: 'февраля',
            3: 'марта',
            4: 'апреля',
            5: 'мая',
            6: 'июня',
            7: 'июля',
            8: 'августа',
            9: 'сентября',
            10: 'октября',
            11: 'ноября',
            12: 'декабря'
        }
        return (
            f'{dt.day} {month_in_russian_genitive[dt.month]}'
            f'{'' if dt_now.year == dt.year else f' {dt.year}'}'
            f' в {dt.hour}:{str(dt.minute).zfill(2)}'
        )

    def shortest_datetime(self, datetime_data: datetime) -> str:
        dt = datetime_data + self.utc_to_local_hours
        dt_now = datetime.now(UTC) + self.utc_to_local_hours
        month_in_russian_genitive = {
            1: 'января',
            2: 'февраля',
            3: 'марта',
            4: 'апреля',
            5: 'мая',
            6: 'июня',
            7: 'июля',
            8: 'августа',
            9: 'сентября',
            10: 'октября',
            11: 'ноября',
            12: 'декабря'
        }
        if (dt.year, dt.month, dt.day) == (dt_now.year, dt_now.month, dt_now.day):
            return f'сегодня в {dt.hour}:{str(dt.minute).zfill(2)}'
        else:
            return f'{dt.day} {month_in_russian_genitive[dt.month]} в {dt.hour}:{str(dt.minute).zfill(2)}'

    def short_date(self, datetime_data: datetime) -> str:
        dt_now = datetime.now(UTC).replace(tzinfo=None) + self.utc_to_local_hours
        dt = datetime_data + self.utc_to_local_hours
        if dt.year == dt_now.year:
            return dt.strftime('%d.%m')
        return dt.strftime('%d.%m.%y')

    def short_date_range(self, start_dt: datetime, end_dt: datetime) -> str:
        dt_now = datetime.now(UTC).replace(tzinfo=None) + self.utc_to_local_hours
        dt_start = start_dt + self.utc_to_local_hours
        dt_end = end_dt + self.utc_to_local_hours
        if dt_start.year == dt_end.year:
            if dt_end.year == dt_now.year:
                return f'{dt_start.strftime("%d.%m")}–{dt_end.strftime("%d.%m")}'
            return f'{dt_start.strftime("%d.%m")}–{dt_end.strftime("%d.%m.%y")}'
        return f'{dt_start.strftime("%d.%m.%y")}–{dt_end.strftime("%d.%m.%y")}'

    @staticmethod
    def get_years_in_russian(years: int) -> str:
        if years == 0:
            return ''
        if 11 <= years % 100 <= 19:
            return f'{years} лет'
        if years % 10 == 1:
            return f'{years} год'
        if 2 <= years % 10 <= 4:
            return f'{years} года'
        return f'{years} лет'

    @staticmethod
    def get_months_in_russian(months: int) -> str:
        if months == 0:
            return ''
        if 11 <= months % 100 <= 19:
            return f'{months} месяцев'
        if months % 10 == 1:
            return f'{months} месяц'
        if 2 <= months % 10 <= 4:
            return f'{months} месяца'
        return f'{months} месяцев'

    @staticmethod
    def add_months(dt: datetime, months: int) -> datetime:
        month_index = (dt.month - 1) + months
        year = dt.year + month_index // 12
        month = month_index % 12 + 1
        day = min(dt.day, calendar.monthrange(year, month)[1])
        return dt.replace(year=year, month=month, day=day)

    @staticmethod
    def calendar_diff(dt1: datetime, dt2: datetime) -> tuple[int, int, int, int, int, int]:
        earlier, later = (dt1, dt2) if dt1 <= dt2 else (dt2, dt1)
        total_months = (later.year - earlier.year) * 12 + (later.month - earlier.month)
        anchor = OutputFormatter.add_months(earlier, total_months)
        if anchor > later:
            total_months -= 1
            anchor = OutputFormatter.add_months(earlier, total_months)
        years, months = divmod(total_months, 12)
        remainder = later - anchor
        days = remainder.days
        hours = remainder.seconds // 3600
        minutes = (remainder.seconds % 3600) // 60
        seconds = remainder.seconds % 60
        return years, months, days, hours, minutes, seconds

    @staticmethod
    def get_days_in_russian(days: int) -> str:
        if 0 <= days < 20:
            days_in_russian = [
                '', '1 день', '2 дня', '3 дня', '4 дня',
                '5 дней', '6 дней', '7 дней', '8 дней', '9 дней',
                '10 дней', '11 дней', '12 дней', '13 дней', '14 дней',
                '15 дней', '16 дней', '17 дней', '18 дней', '19 дней'
            ]
            return days_in_russian[days]
        elif 20 <= days < 100:
            word_in_russian = [
                'дней', 'день', 'дня', 'дня', 'дня',
                'дней', 'дней', 'дней', 'дней', 'дней'
            ]
            return f'{days} {word_in_russian[days % 10]}'
        else:
            if days % 100 == 0:
                return f'{days} дней'
            else:
                return f'{days} {OutputFormatter.get_days_in_russian(days % 100).split(' ')[-1]}'

    @staticmethod
    def get_hours_in_russian(hours: int) -> str:
        hours_in_russian = [
            '', '1 час', '2 часа', '3 часа', '4 часа',
            '5 часов', '6 часов', '7 часов', '8 часов', '9 часов',
            '10 часов', '11 часов', '12 часов', '13 часов', '14 часов',
            '15 часов', '16 часов', '17 часов', '18 часов', '19 часов',
            '20 часов', '21 час', '22 часа', '23 часа'
        ]
        return hours_in_russian[hours]

    @staticmethod
    def get_minutes_in_russian(minutes: int) -> str:
        minutes_in_russian = [
            '', '1 минуту', '2 минуты', '3 минуты', '4 минуты',
            '5 минут', '6 минут', '7 минут', '8 минут', '9 минут',
            '10 минут', '11 минут', '12 минут', '13 минут', '14 минут',
            '15 минут', '16 минут', '17 минут', '18 минут', '19 минут',
            '20 минут', '21 минуту', '22 минуты', '23 минуты', '24 минуты',
            '25 минут', '26 минут', '27 минут', '28 минут', '29 минут',
            '30 минут', '31 минуту', '32 минуты', '33 минуты', '34 минуты',
            '35 минут', '36 минут', '37 минут', '38 минут', '39 минут',
            '40 минут', '41 минуту', '42 минуты', '43 минуты', '44 минуты',
            '45 минут', '46 минут', '47 минут', '48 минут', '49 минут',
            '50 минут', '51 минуту', '52 минуты', '53 минуты', '54 минуты',
            '55 минут', '56 минут', '57 минут', '58 минут', '59 минут'
        ]
        return minutes_in_russian[minutes]

    @staticmethod
    def get_seconds_in_russian(seconds: int) -> str:
        seconds_in_russian = [
            '', '1 секунду', '2 секунды', '3 секунды', '4 секунды',
            '5 секунд', '6 секунд', '7 секунд', '8 секунд', '9 секунд',
            '10 секунд', '11 секунд', '12 секунд', '13 секунд', '14 секунд',
            '15 секунд', '16 секунд', '17 секунд', '18 секунд', '19 секунд',
            '20 секунд', '21 секунду', '22 секунды', '23 секунды', '24 секунды',
            '25 секунд', '26 секунд', '27 секунд', '28 секунд', '29 секунд',
            '30 секунд', '31 секунду', '32 секунды', '33 секунды', '34 секунды',
            '35 секунд', '36 секунд', '37 секунд', '38 секунд', '39 секунд',
            '40 секунд', '41 секунду', '42 секунды', '43 секунды', '44 секунды',
            '45 секунд', '46 секунд', '47 секунд', '48 секунд', '49 секунд',
            '50 секунд', '51 секунду', '52 секунды', '53 секунды', '54 секунды',
            '55 секунд', '56 секунд', '57 секунд', '58 секунд', '59 секунд'
        ]
        return seconds_in_russian[seconds]

    def event_datetime(
            self,
            event: Event,
            start_datetime_data: Optional[str],
            end_datetime_data: Optional[str],
            show_datetime: bool,
            dt_event: Optional[datetime] = None
    ) -> str:
        dt_now = datetime.now(UTC).replace(tzinfo=None) + self.utc_to_local_hours
        if not dt_event:
            dt_event_start = self.to_datetime(start_datetime_data) + self.utc_to_local_hours
            dt_event_end = self.to_datetime(end_datetime_data) + self.utc_to_local_hours
            if dt_now < dt_event_start:
                dt_event = dt_event_start
            else:
                dt_event = dt_event_end
        else:
            dt_event_start = None
            dt_event += self.utc_to_local_hours
        years, months, days, hours, minutes, seconds = self.calendar_diff(dt_event, dt_now)

        event_name = {
            Event.CW: 'КВ',
            Event.RW: 'Рейды',
            Event.CWL: 'ЛВК',
            Event.CWLW: 'Война',
            Event.CG: 'ИК'
        }

        event_name_genitive = {
            Event.CW: 'КВ',
            Event.RW: 'рейдов',
            Event.CWL: 'ЛВК',
            Event.CWLW: 'войны',
            Event.CG: 'ИК'
        }

        event_verbs = {
            Event.CW: ('начнётся', 'закончится', 'закончилась'),
            Event.RW: ('начнутся', 'закончатся', 'закончились'),
            Event.CWL: ('начнётся', 'закончится', 'закончилась'),
            Event.CWLW: ('начнётся', 'закончится', 'закончилась'),
            Event.CG: ('начнутся', 'закончатся', 'закончились')
        }

        event_action_name = {
            Event.TR: 'Обновление магазина торговца',
            Event.LR: 'Сброс лиги',
            Event.SE: 'Конец сезона'
        }

        event_action = {
            Event.TR: 'Магазин торговца обновится',
            Event.LR: 'Лига сбросится',
            Event.SE: 'Сезон закончится'
        }

        if years != 0:
            dt_diff_str = self.get_years_in_russian(years)
            if months != 0:
                dt_diff_str += ' и ' + self.get_months_in_russian(months)
        elif months != 0:
            dt_diff_str = self.get_months_in_russian(months)
            if days != 0:
                dt_diff_str += ' и ' + self.get_days_in_russian(days)
        elif days != 0:
            dt_diff_str = self.get_days_in_russian(days)
            if hours != 0:
                dt_diff_str += ' и ' + self.get_hours_in_russian(hours)
        elif hours != 0:
            dt_diff_str = self.get_hours_in_russian(hours)
            if minutes != 0:
                dt_diff_str += ' и ' + self.get_minutes_in_russian(minutes)
        elif minutes != 0:
            dt_diff_str = self.get_minutes_in_russian(minutes)
            if minutes < 10 and seconds != 0:
                dt_diff_str += ' и ' + self.get_seconds_in_russian(seconds)
        elif seconds != 0:
            dt_diff_str = self.get_seconds_in_russian(seconds)
        else:
            dt_diff_str = ''

        output_string = ''
        if dt_event_start:
            if dt_now < dt_event_start:
                if show_datetime:
                    output_string += (
                        'Начало ' + event_name_genitive[event] + ': '
                        + self.short_datetime(dt_event - self.utc_to_local_hours) + ','
                    )
                else:
                    output_string += event_name[event] + ' ' + event_verbs[event][0]
            else:
                if show_datetime:
                    output_string += (
                        'Конец ' + event_name_genitive[event] + ': ' +
                        self.short_datetime(dt_event - self.utc_to_local_hours) + ','
                    )
                else:
                    output_string += (
                        event_name[event] + ' ' +
                        (event_verbs[event][1 if dt_now < dt_event and dt_diff_str != '' else 2])
                    )
        else:
            if show_datetime:
                output_string += (
                    event_action_name[event] + ': ' +
                    self.short_datetime(dt_event - self.utc_to_local_hours) + ','
                )
            else:
                output_string += event_action[event]
        if dt_diff_str == '':
            output_string += ' только что'
        elif dt_now < dt_event:
            output_string += f' через {dt_diff_str}'
        else:
            output_string += f' {dt_diff_str} назад'
        return output_string

    def get_event_datetime(self, dt_start: datetime, dt_end: datetime) -> datetime:
        dt_now = datetime.now(UTC).replace(tzinfo=None) + self.utc_to_local_hours
        if dt_now < dt_start + self.utc_to_local_hours:
            return dt_start
        else:
            return dt_end

    def event_remaining_or_passed(self, dt_data: str) -> str:
        dt_now = datetime.now(UTC).replace(tzinfo=None) + self.utc_to_local_hours
        dt_event = self.to_datetime(dt_data) + self.utc_to_local_hours

        years, months, days, hours, minutes, seconds = self.calendar_diff(dt_event, dt_now)

        if years != 0:
            dt_diff_str = self.get_years_in_russian(years)
        elif months != 0:
            dt_diff_str = self.get_months_in_russian(months)
        elif days != 0:
            dt_diff_str = self.get_days_in_russian(days)
        elif hours != 0:
            dt_diff_str = self.get_hours_in_russian(hours)
        elif minutes != 0:
            dt_diff_str = self.get_minutes_in_russian(minutes)
        elif seconds != 0:
            dt_diff_str = self.get_seconds_in_russian(seconds)
        else:
            dt_diff_str = ''

        if dt_diff_str == '':
            return 'только что'
        elif dt_now < dt_event:
            return f'через {dt_diff_str}'
        else:
            return f'{dt_diff_str} назад'

    @staticmethod
    def state(event: Optional[dict]) -> Optional[str]:
        return event['state'] if event else None

    @staticmethod
    def war_result(war: dict) -> str:
        clan_result = (war['clan']['stars'], war['clan']['destructionPercentage'])
        opponent_result = (war['opponent']['stars'], war['opponent']['destructionPercentage'])
        if clan_result > opponent_result:
            return f'🎉 Победа!\n'
        elif clan_result < opponent_result:
            return f'😢 Поражение\n'
        else:
            return f'⚖️ Ничья\n'

    @staticmethod
    def war_state_emoji(
            state: Optional[str],
            clan_stars: Optional[int], clan_destruction: Optional[float],
            opponent_stars: Optional[int], opponent_destruction: Optional[float]
    ) -> str:
        if state == 'warEnded':
            clan_result = (clan_stars or 0, clan_destruction or 0.0)
            opponent_result = (opponent_stars or 0, opponent_destruction or 0.0)
            if clan_result > opponent_result:
                return '✅'
            elif clan_result < opponent_result:
                return '❌'
            else:
                return '🟰'
        elif state == 'inWar':
            return '🗡'
        elif state == 'preparation':
            return '⚙️'
        elif state == 'notInWar':
            return ''
        else:
            return '❓'

    def war_log(self, clan_war_log: dict) -> str:
        text = f'Ход войны противника:\n'
        only_clan_war_log = [
            prev_clan_war
            for prev_clan_war in clan_war_log['items']
            if prev_clan_war.get('attacksPerMember', 0) == 2
        ]
        for prev_clan_war in only_clan_war_log[:10]:
            clan_result = (prev_clan_war['clan']['stars'], prev_clan_war['clan']['destructionPercentage'])
            opponent_result = (prev_clan_war['opponent']['stars'], prev_clan_war['opponent']['destructionPercentage'])
            if clan_result > opponent_result:
                text += '✅ '
            elif clan_result < opponent_result:
                text += '❌ '
            else:
                text += '🟰 '
            text += (
                f'{prev_clan_war['clan']['stars']} ⭐ vs {prev_clan_war['opponent']['stars']} ⭐, '
                f'{prev_clan_war['teamSize']} 🪖 ({self.event_remaining_or_passed(prev_clan_war['endTime'])})\n'
            )
        if len(only_clan_war_log[:10]) == 0:
            text += f'\nСписок пуст\n'
        return text

    def opponent_info(self, war_win_streak: Optional[int], clan_war_log: Optional[dict]):
        if war_win_streak is None:
            text = (
                f'\n'
                f'Серия побед противника недоступна\n'
                f'\n'
            )
        else:
            text = (
                f'\n'
                f'Серия побед противника: {self.separate_thousands(war_win_streak)}\n'
                f'\n'
            )
        if clan_war_log is None:
            text += f'Ход войны противника недоступен'
        else:
            text += f'{self.war_log(clan_war_log)}'
        return text

    def war_members(self, war_clan_members: list, clan_map_position_by_player: dict, rows: list[Record]) -> str:
        war_member_info = {
            row['player_tag']: (
                f'{self.to_html(row['player_name'])} {self.get_player_info_with_emoji(
                    row['town_hall_level'],
                    row['barbarian_king_level'],
                    row['archer_queen_level'],
                    row['minion_prince_level'],
                    row['grand_warden_level'],
                    row['royal_champion_level'],
                    row['dragon_duke_level']
                )}'
            )
            for row in rows
        }
        war_member_lines = [''] * len(clan_map_position_by_player)
        for member in war_clan_members:
            war_member_lines[clan_map_position_by_player[member['tag']] - 1] = (
                f'{clan_map_position_by_player[member['tag']]}. '
                f'{war_member_info.get(member['tag'], self.to_html(member['name']))}'
            )
        text = '\n'.join(war_member_lines)
        return text

    def cw_preparation(
            self, cw: dict,
            show_opponent_info: bool, war_win_streak: Optional[int], clan_war_log: Optional[dict]
    ) -> str:
        text = (
            f'{self.to_html(cw['clan']['name'])} vs {self.to_html(cw['opponent']['name'])}\n'
            f'{cw['teamSize']} 🪖 vs {cw['teamSize']} 🪖\n'
            f'\n'
            f'{self.event_datetime(Event.CW, cw['startTime'], cw['endTime'], False)}\n'
        )
        if show_opponent_info:
            text += self.opponent_info(war_win_streak, clan_war_log)
        return text

    def cw_in_war_or_war_ended(
            self, cw: dict,
            show_opponent_info: bool, war_win_streak: Optional[int], clan_war_log: Optional[dict]
    ) -> str:
        text = (
            f'{self.event_datetime(Event.CW, cw['startTime'], cw['endTime'], True)}\n'
            f'\n'
            f'{self.to_html(cw['clan']['name'])} vs {self.to_html(cw['opponent']['name'])}\n'
            f'{cw['teamSize']} 🪖 vs {cw['teamSize']} 🪖\n'
            f'{cw['clan']['attacks']} 🗡 vs {cw['opponent']['attacks']} 🗡\n'
            f'{cw['clan']['stars']} ⭐ vs {cw['opponent']['stars']} ⭐\n'
            f'{format(cw['clan']['destructionPercentage'], '.2f')}% vs '
            f'{format(cw['opponent']['destructionPercentage'], '.2f')}%\n'
        )
        if self.state(cw) == 'warEnded':
            text += self.war_result(cw)
        if show_opponent_info:
            text += self.opponent_info(war_win_streak, clan_war_log)
        return text

    def cwlw_preparation(
            self, cwlw: dict, cwl_season: str, show_half: bool, cwl_day: int,
            show_opponent_info: bool, war_win_streak: Optional[int], clan_war_log: Optional[dict]
    ) -> str:
        text = (
            f'Сезон ЛВК: {self.season(cwl_season, show_half)}, день {cwl_day + 1}\n'
            f'{self.to_html(cwlw['clan']['name'])} vs {self.to_html(cwlw['opponent']['name'])}\n'
            f'{cwlw['teamSize']} 🪖 vs {cwlw['teamSize']} 🪖\n'
            f'\n'
            f'{self.event_datetime(Event.CWLW, cwlw['startTime'], cwlw['endTime'], False)}\n'
        )
        if show_opponent_info:
            text += self.opponent_info(war_win_streak, clan_war_log)
        return text

    def cwlw_in_war_or_war_ended(
            self, cwlw: dict, cwl_season: str, show_half: bool, cwl_day: int,
            show_opponent_info: bool, war_win_streak: Optional[int], clan_war_log: Optional[dict]
    ) -> str:
        text = (
            f'{self.event_datetime(Event.CWLW, cwlw['startTime'], cwlw['endTime'], True)}\n'
            f'\n'
            f'Сезон ЛВК: {self.season(cwl_season, show_half)}, день {cwl_day + 1}\n'
            f'{self.to_html(cwlw['clan']['name'])} vs {self.to_html(cwlw['opponent']['name'])}\n'
            f'{cwlw['teamSize']} 🪖 vs {cwlw['teamSize']} 🪖\n'
            f'{cwlw['clan']['attacks']} 🗡 vs {cwlw['opponent']['attacks']} 🗡\n'
            f'{cwlw['clan']['stars']} ⭐ vs {cwlw['opponent']['stars']} ⭐\n'
            f'{format(cwlw['clan']['destructionPercentage'], '.2f')}% vs '
            f'{format(cwlw['opponent']['destructionPercentage'], '.2f')}%\n'
        )
        if self.state(cwlw) == 'warEnded':
            text += self.war_result(cwlw)
        if show_opponent_info:
            text += self.opponent_info(war_win_streak, clan_war_log)
        return text

    def raids_ongoing_or_ended(self, raids: dict) -> str:
        attack_log = raids.get('attackLog')
        if attack_log is not None:
            completed_raids = len([
                raid for raid in attack_log
                if all(district['destructionPercent'] == 100 for district in raid['districts'])
            ])
        else:
            completed_raids = raids.get('raidsCompleted', 0)
        text = (
            f'{self.event_datetime(Event.RW, raids['startTime'], raids['endTime'], True)}\n'
            f'\n'
            f'Завершено рейдов: {completed_raids} ⚔️\n'
        )
        if attack_log and len(attack_log) > 0:
            current_raid_districts = attack_log[-1]['districts']
            text += (
                f'Уничтожено районов в текущем рейде: '
                f'{len([district for district in current_raid_districts if district['destructionPercent'] == 100])} '
                f'/ {len(current_raid_districts)} 🏰\n'
            )
        text += (
            f'Сделано атак: {raids.get('totalAttacks', 0)} / {6 * 50} 🗡️\n'
            f'Получено столичного золота: {self.separate_thousands(raids.get('capitalTotalLoot', 0))} {self.get_capital_gold_emoji()}\n'
        )
        if self.state(raids) in ['ended'] and 'offensiveReward' in raids and 'defensiveReward' in raids:
            text += (
                f'Награда за 6 атак: '
                f'{self.separate_thousands(int(raids['offensiveReward']) * 6 + int(raids['defensiveReward']))} '
                f'{self.get_raid_medal_emoji()}\n'
            )
        return text

    def clan_games_ongoing_or_ended(self, cg: dict) -> str:
        text = f'{self.event_datetime(Event.CG, cg['startTime'], cg['endTime'], True)}\n'
        return text

    @staticmethod
    def calculate_next_raid_weekend() -> tuple[datetime, datetime]:
        dt_now = datetime.now(UTC)
        if (dt_now.weekday(), dt_now.hour) < (0, 7):
            dt_end = datetime(year=dt_now.year, month=dt_now.month, day=dt_now.day, hour=7)
            dt_begin = dt_end - timedelta(days=3)
            return dt_begin, dt_end
        else:
            dt_now = datetime.now(UTC)
            dt_friday = dt_now + timedelta(days=4 - dt_now.weekday())
            dt_begin = datetime(year=dt_friday.year, month=dt_friday.month, day=dt_friday.day, hour=7)
            return dt_begin, dt_begin + timedelta(days=3)

    @staticmethod
    def calculate_next_trader_refresh() -> datetime:
        dt_now = datetime.now(UTC)
        if dt_now.weekday() == 1 and dt_now.hour < 8:
            return datetime(year=dt_now.year, month=dt_now.month, day=dt_now.day, hour=8)
        elif dt_now.weekday() == 1 and dt_now.hour >= 8:
            days_until_next_tuesday = 7
            next_tuesday = dt_now + timedelta(days=days_until_next_tuesday)
            return datetime(year=next_tuesday.year, month=next_tuesday.month, day=next_tuesday.day, hour=8)
        else:
            days_until_next_tuesday = (1 - dt_now.weekday() + 7) % 7
            next_tuesday = dt_now + timedelta(days=days_until_next_tuesday)
            return datetime(year=next_tuesday.year, month=next_tuesday.month, day=next_tuesday.day, hour=8)

    @staticmethod
    def calculate_next_clan_games() -> tuple[datetime, datetime]:
        dt_now = datetime.now(UTC)
        if (dt_now.day, dt_now.hour) < (28, 8):
            return (
                datetime(year=dt_now.year, month=dt_now.month, day=22, hour=8),
                datetime(year=dt_now.year, month=dt_now.month, day=28, hour=8)
            )
        else:
            return (
                datetime(
                    year=dt_now.year if dt_now.month < 12 else dt_now.year + 1,
                    month=dt_now.month + 1 if dt_now.month < 12 else 1,
                    day=22,
                    hour=8
                ),
                datetime(
                    year=dt_now.year if dt_now.month < 12 else dt_now.year + 1,
                    month=dt_now.month + 1 if dt_now.month < 12 else 1,
                    day=28,
                    hour=8
                )
            )

    @staticmethod
    def calculate_next_cwl() -> tuple[datetime, datetime]:
        dt_now = datetime.now(UTC)
        if (dt_now.day, dt_now.hour) < (11, 8):
            return (
                datetime(year=dt_now.year, month=dt_now.month, day=1, hour=8),
                datetime(year=dt_now.year, month=dt_now.month, day=11, hour=8)
            )
        else:
            return (
                datetime(
                    year=dt_now.year if dt_now.month < 12 else dt_now.year + 1,
                    month=dt_now.month + 1 if dt_now.month < 12 else 1,
                    day=1,
                    hour=8
                ),
                datetime(
                    year=dt_now.year if dt_now.month < 12 else dt_now.year + 1,
                    month=dt_now.month + 1 if dt_now.month < 12 else 1,
                    day=1,
                    hour=8
                )
            )

    @staticmethod
    def calculate_next_season_end() -> datetime:
        dt_now = datetime.now(UTC)
        if (dt_now.day, dt_now.hour) < (1, 8):
            return datetime(year=dt_now.year, month=dt_now.month, day=1, hour=8)
        else:
            return datetime(
                year=dt_now.year if dt_now.month < 12 else dt_now.year + 1,
                month=dt_now.month + 1 if dt_now.month < 12 else 1,
                day=1,
                hour=8
            )

    @staticmethod
    def calculate_next_league_reset() -> datetime:
        first_reset = datetime(2026, 4, 20, 8)
        cycle_days = 28
        dt_now = datetime.now(UTC).replace(tzinfo=None)
        elapsed = (dt_now - first_reset).total_seconds()
        cycle_seconds = 28 * 24 * 60 * 60
        full_cycles = int(elapsed // cycle_seconds)
        current_reset = first_reset + timedelta(days=full_cycles * cycle_days)
        return current_reset + timedelta(days=cycle_days)

    @staticmethod
    def calculate_map_positions(war_clan_members: list) -> dict:
        map_position = {}
        for member in war_clan_members:
            map_position[member['tag']] = member['mapPosition']
        map_position = {
            item[0]: i + 1
            for i, item in enumerate(sorted(map_position.items(), key=lambda item: item[1]))
        }
        return map_position

    def get_map(
            self,
            clan_map_position_by_player: dict,
            opponent_map_position_by_player: dict,
            clan_data: dict,
            opponent_data: dict
    ) -> str:
        clan_player_name_by_player_tag = {
            clan_member['tag']: clan_member['name']
            for clan_member
            in clan_data['members']
        }
        opponent_member_lines = [''] * len(opponent_map_position_by_player)
        for opponent_member in opponent_data['members']:
            if opponent_member.get('bestOpponentAttack') is not None:
                best_opponent_attack = opponent_member['bestOpponentAttack']
                opponent_member_lines[opponent_map_position_by_player[opponent_member['tag']] - 1] += (
                    f'{opponent_map_position_by_player[opponent_member['tag']]}. '
                )
                if best_opponent_attack['stars'] > 0:
                    opponent_member_lines[opponent_map_position_by_player[opponent_member['tag']] - 1] += (
                        f'{'⭐' * best_opponent_attack['stars']} ({best_opponent_attack['destructionPercentage']}%) '
                    )
                else:
                    opponent_member_lines[opponent_map_position_by_player[opponent_member['tag']] - 1] += (
                        f'{best_opponent_attack['destructionPercentage']}% '
                    )
                opponent_member_lines[opponent_map_position_by_player[opponent_member['tag']] - 1] += (
                    f'⬅️ '
                    f'{clan_map_position_by_player[best_opponent_attack['attackerTag']]}. '
                    f'{self.to_html(clan_player_name_by_player_tag[best_opponent_attack['attackerTag']])}'
                )
            else:
                opponent_member_lines[opponent_map_position_by_player[opponent_member['tag']] - 1] += (
                    f'{opponent_map_position_by_player[opponent_member['tag']]}. 0%'
                )
        return '\n'.join(opponent_member_lines)

    def get_attacks(
            self,
            clan_map_position_by_player: dict,
            opponent_map_position_by_player: dict,
            clan_data: dict,
            opponent_data: dict,
            desired_attacks_spent: int
    ) -> str:
        opponent_player_name_by_player_tag = {
            opponent_member['tag']: opponent_member['name']
            for opponent_member
            in opponent_data['members']
        }
        cw_member_lines = [''] * len(clan_map_position_by_player)
        for member in clan_data['members']:
            cw_member_lines[clan_map_position_by_player[member['tag']] - 1] += (
                f'{clan_map_position_by_player[member['tag']]}. '
                f'{self.to_html(member['name'])}: {len(member.get('attacks', []))} / {desired_attacks_spent}\n'
            )
            for attack in member.get('attacks', []):
                if attack['stars'] != 0:
                    cw_member_lines[clan_map_position_by_player[member['tag']] - 1] += (
                        f'{'⭐' * attack['stars']} ({attack['destructionPercentage']}%) '
                        f'➡️ {opponent_map_position_by_player[attack['defenderTag']]}. '
                        f'{self.to_html(opponent_player_name_by_player_tag[attack['defenderTag']])}\n'
                    )
                else:
                    cw_member_lines[clan_map_position_by_player[member['tag']] - 1] += (
                        f'{attack['destructionPercentage']}% '
                        f'➡️ {opponent_map_position_by_player[attack['defenderTag']]}. '
                        f'{self.to_html(opponent_player_name_by_player_tag[attack['defenderTag']])}\n'
                    )
        return '\n'.join(cw_member_lines)

    @staticmethod
    async def calculate_hero_equipment_progress(hero_equipments: list, return_percentage: bool) -> tuple:
        regular_equipment_max_level = 18
        epic_equipment_max_level = 27
        available_hero_equipments = OutputFormatter.get_available_hero_equipments()
        regular_equipment_amount = sum(
            hero_equipment.max_level == regular_equipment_max_level
            for hero_equipment in available_hero_equipments.values()
        )
        epic_equipment_amount = sum(
            hero_equipment.max_level == epic_equipment_max_level
            for hero_equipment in available_hero_equipments.values()
        )
        shiny_ore_cumulative_price = [
            0, 120, 360, 760, 1360, 2200, 3320, 4760, 6560,
            8460, 10460, 12560, 14760, 17060, 19460, 21960, 24560, 27260,
            30060, 32960, 35960, 39060, 42260, 45560, 48960, 52460, 56060
        ]
        glowy_ore_cumulative_price = [
            0, 0, 20, 20, 20, 120, 120, 120, 320,
            320, 320, 720, 720, 720, 1320, 1320, 1320, 1920,
            1920, 1920, 2520, 2520, 2520, 3120, 3120, 3120, 3720
        ]
        starry_ore_cumulative_price = [
            0, 0, 0, 0, 0, 0, 0, 0, 10,
            10, 10, 30, 30, 30, 60, 60, 60, 110,
            110, 110, 210, 210, 210, 330, 330, 330, 480
        ]
        shiny_ore_amount = 0
        glowy_ore_amount = 0
        starry_ore_amount = 0
        levels_amount = 0
        total_shiny_ore_amount = (
                shiny_ore_cumulative_price[regular_equipment_max_level - 1] * regular_equipment_amount +
                shiny_ore_cumulative_price[epic_equipment_max_level - 1] * epic_equipment_amount
        )
        total_glowy_ore_amount = (
                glowy_ore_cumulative_price[regular_equipment_max_level - 1] * regular_equipment_amount +
                glowy_ore_cumulative_price[epic_equipment_max_level - 1] * epic_equipment_amount
        )
        total_starry_ore_amount = (
                starry_ore_cumulative_price[epic_equipment_max_level - 1] * epic_equipment_amount
        )
        total_levels_amount = (
                regular_equipment_max_level * regular_equipment_amount +
                epic_equipment_max_level * epic_equipment_amount
        )
        for hero_equipment in hero_equipments:
            if hero_equipment['name'] in available_hero_equipments:
                shiny_ore_amount += shiny_ore_cumulative_price[hero_equipment['level'] - 1]
                glowy_ore_amount += glowy_ore_cumulative_price[hero_equipment['level'] - 1]
                if hero_equipment['maxLevel'] == 27:
                    starry_ore_amount += starry_ore_cumulative_price[hero_equipment['level'] - 1]
                levels_amount += hero_equipment['level']
        if return_percentage:
            return (
                shiny_ore_amount / total_shiny_ore_amount,
                glowy_ore_amount / total_glowy_ore_amount,
                starry_ore_amount / total_starry_ore_amount,
                levels_amount / total_levels_amount
            )
        else:
            return (
                shiny_ore_amount, glowy_ore_amount, starry_ore_amount, levels_amount,
                total_shiny_ore_amount, total_glowy_ore_amount, total_starry_ore_amount, total_levels_amount
            )

    @staticmethod
    def get_available_hero_equipments() -> dict[str, HeroEquipment]:
        available_hero_equipments = {
            'Barbarian Puppet': HeroEquipment('Кукла-варвар', 18, Hero.barbarian_king),
            'Rage Vial': HeroEquipment('Фиал ярости', 18, Hero.barbarian_king),
            'Earthquake Boots': HeroEquipment('Землетрясущие ботинки', 18, Hero.barbarian_king),
            'Vampstache': HeroEquipment('Вампирские усы', 18, Hero.barbarian_king),
            'Giant Gauntlet': HeroEquipment('Перчатка гиганта', 27, Hero.barbarian_king),
            'Spiky Ball': HeroEquipment('Мяч с шипами', 27, Hero.barbarian_king),
            'Snake Bracelet': HeroEquipment('Змеиный браслет', 27, Hero.barbarian_king),
            'Stick Horse': HeroEquipment('Лошадка на палке', 27, Hero.barbarian_king),

            'Archer Puppet': HeroEquipment('Кукла-лучница', 18, Hero.archer_queen),
            'Invisibility Vial': HeroEquipment('Фиал невидимости', 18, Hero.archer_queen),
            'Giant Arrow': HeroEquipment('Гигантская стрела', 18, Hero.archer_queen),
            'Healer Puppet': HeroEquipment('Кукла-целительница', 18, Hero.archer_queen),
            'Frozen Arrow': HeroEquipment('Ледяная стрела', 27, Hero.archer_queen),
            'Magic Mirror': HeroEquipment('Волшебное зеркало', 27, Hero.archer_queen),
            'Action Figure': HeroEquipment('Солдатик', 27, Hero.archer_queen),
            'Monolith Arrow': HeroEquipment('Монолитная стрела', 27, Hero.archer_queen),

            'Henchmen Puppet': HeroEquipment('Кукольные приспешники', 18, Hero.minion_prince),
            'Dark Orb': HeroEquipment('Сфера тьмы', 18, Hero.minion_prince),
            'Metal Pants': HeroEquipment('Железные штаны', 18, Hero.minion_prince),
            'Noble Iron': HeroEquipment('Королевская гантель', 18, Hero.minion_prince),
            'Dark Crown': HeroEquipment('Темная корона', 27, Hero.minion_prince),
            'Meteor Staff': HeroEquipment('Метеоритный посох', 27, Hero.minion_prince),

            'Eternal Tome': HeroEquipment('Книга вечности', 18, Hero.grand_warden),
            'Life Gem': HeroEquipment('Кристалл жизни', 18, Hero.grand_warden),
            'Rage Gem': HeroEquipment('Кристалл ярости', 18, Hero.grand_warden),
            'Healing Tome': HeroEquipment('Книга исцеления', 18, Hero.grand_warden),
            'Fireball': HeroEquipment('Огненный шар', 27, Hero.grand_warden),
            'Lavaloon Puppet': HeroEquipment('Кукла-лавашар', 27, Hero.grand_warden),
            'Heroic Torch': HeroEquipment('Факел героев', 27, Hero.grand_warden),

            'Royal Gem': HeroEquipment('Королевский кристалл', 18, Hero.royal_champion),
            'Seeking Shield': HeroEquipment('Щит-искатель', 18, Hero.royal_champion),
            'Hog Rider Puppet': HeroEquipment('Кукла-всадник на кабане', 18, Hero.royal_champion),
            'Haste Vial': HeroEquipment('Фиал спешки', 18, Hero.royal_champion),
            'Rocket Spear': HeroEquipment('Копье-ракета', 27, Hero.royal_champion),
            'Electro Boots': HeroEquipment('Электросапоги', 27, Hero.royal_champion),
            'Frost Flake': HeroEquipment('Снежинка', 27, Hero.royal_champion),

            'Fire Heart': HeroEquipment('Огненное сердце', 18, Hero.dragon_duke),
            'Flame Blower': HeroEquipment('Огнедув', 18, Hero.dragon_duke),
            'Stun Blaster': HeroEquipment('Шоковый бластер', 18, Hero.dragon_duke),
            'Electro Fangs': HeroEquipment('Электроклыки', 18, Hero.dragon_duke),
            'Rocket Backpack': HeroEquipment('Ракетный ранец', 27, Hero.dragon_duke)
        }
        return available_hero_equipments

    @staticmethod
    def attacks_count_to_text(attacks_count: int) -> str:
        if attacks_count == 1:
            return '1 атака'
        if attacks_count == 2:
            return '2 атаки'
        if attacks_count == 3:
            return '3 атаки'
        if attacks_count == 4:
            return '4 атаки'
        if 5 <= attacks_count <= 20:
            return f'{attacks_count} атак'
        else:
            return f'кол-во атак: {attacks_count}'

    @staticmethod
    def skips_count_to_text(skips_count: int) -> str:
        if skips_count == 0:
            return '0 пропусков'
        if skips_count == 1:
            return '1 пропуск'
        if skips_count == 2:
            return '2 пропуска'
        if skips_count == 3:
            return '3 пропуска'
        if skips_count == 4:
            return '4 пропуска'
        if 5 <= skips_count <= 20:
            return f'{skips_count} пропусков'
        else:
            return f'кол-во пропусков: {skips_count}'

    @staticmethod
    def points_count_to_text(points_count: float) -> str:
        if points_count != int(points_count):
            return f'{OutputFormatter.format_and_rstrip(points_count, 6)} балла'
        formatted = OutputFormatter.separate_thousands(int(points_count))
        if 5 <= abs(points_count) % 100 <= 20:
            return f'{formatted} баллов'
        if abs(points_count) % 10 == 1:
            return f'{formatted} балл'
        if 2 <= abs(points_count) % 10 <= 4:
            return f'{formatted} балла'
        else:
            return f'{formatted} баллов'

    @staticmethod
    def separate_thousands(number: int | float) -> str:
        return f'{number:,}'.replace(',', ' ')

    @staticmethod
    def format_and_rstrip(number, decimal_places):
        formatted_string = f'{number:,.{decimal_places}f}'.replace(',', ' ')
        if '.' in formatted_string:
            formatted_string = formatted_string.rstrip('0')
            if formatted_string.endswith('.'):
                formatted_string = formatted_string.rstrip('.')
        return formatted_string

    @staticmethod
    def avg(lst: list[int]) -> float | int:
        average = round(sum(lst) / len(lst), 2)
        if average == int(average):
            return int(average)
        else:
            return average

    @staticmethod
    def str_sort_key(value: str) -> tuple[str, str]:
        return str.lower(value), value
