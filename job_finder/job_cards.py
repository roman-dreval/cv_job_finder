"""The Found list as cards (spec section 30): a job a card, its title and age on top, the company, the place and the
level mark below. The window fills each item (its text is the title, its roles the rest); the delegate only paints."""
from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QStyle, QStyledItemDelegate, QTableWidget

from job_finder import style

META_ROLE = Qt.UserRole + 1   # the second line: "ACME · Remote"
AGE_ROLE = Qt.UserRole + 2    # "2 days ago", "30 days ago · reposted"
BADGE_ROLE = Qt.UserRole + 3  # the level mark: "Junior", "Intern"…; "" for none
CARD_HEIGHT = 76  # a row: the card and the gap around it
GAP_X, GAP_Y = 10, 5  # around a card
PAD_X, PAD_Y = 16, 9  # inside a card
SPACE = 16  # between the title and the age, the second line and the mark


def short_place(city: str) -> str:
    """The list's place: "Remote" for any remote job ("Remote (Albania, Andorra …)"), else the city as given."""
    return "Remote" if city.startswith("Remote") else city


def meta_line(company: str, city: str) -> str:
    """The card's second line, "ACME · Remote", without the parts a site doesn't give."""
    return " · ".join(part for part in (company, short_place(city)) if part)


class JobCardDelegate(QStyledItemDelegate):
    """Paints a job as a card: the item's text is the title (bold font: a new job; foreground: muted for an old or
    removed one), its roles the age, the second line and the level mark."""

    def paint(self, painter: QPainter, option, index) -> None:
        colors = style.COLORS
        selected = bool(option.state & QStyle.State_Selected)
        border = colors["accent"] if selected else colors["muted"] if option.state & QStyle.State_MouseOver \
            else colors["border"]
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        card = QRectF(option.rect.adjusted(GAP_X, GAP_Y, -GAP_X, -GAP_Y)).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(border), 1))
        painter.setBrush(QColor(colors["accent_soft"] if selected else colors["alt"]))
        painter.drawRoundedRect(card, 8, 8)
        inner = option.rect.adjusted(GAP_X + PAD_X, GAP_Y + PAD_Y, -GAP_X - PAD_X, -GAP_Y - PAD_Y)

        item_font = index.data(Qt.FontRole)
        title_font = QFont(option.font)
        title_font.setPointSizeF(10.5)
        title_font.setWeight(QFont.Bold if item_font is not None and item_font.bold() else QFont.DemiBold)
        small = QFont(option.font)
        small.setPointSizeF(9.5)
        small.setWeight(QFont.Normal)
        title_metrics, small_metrics = QFontMetrics(title_font), QFontMetrics(small)

        top = QRect(inner.left(), inner.top(), inner.width(), title_metrics.height())
        age = index.data(AGE_ROLE) or ""
        age_width = small_metrics.horizontalAdvance(age)  # the age keeps its whole width, the title takes the rest
        painter.setFont(small)
        painter.setPen(QColor(colors["muted"]))
        painter.drawText(top, Qt.AlignRight | Qt.AlignVCenter, age)
        brush = index.data(Qt.ForegroundRole)
        title_width = max(0, top.width() - age_width - SPACE)
        painter.setFont(title_font)
        painter.setPen(brush.color() if brush is not None else QColor(colors["text"]))
        painter.drawText(QRect(top.left(), top.top(), title_width, top.height()), Qt.AlignLeft | Qt.AlignVCenter,
                         title_metrics.elidedText(index.data(Qt.DisplayRole) or "", Qt.ElideRight, title_width))

        bottom = QRect(inner.left(), inner.bottom() - small_metrics.height() - 1, inner.width(),
                       small_metrics.height() + 2)
        mark_width = self._paint_mark(painter, bottom, index.data(BADGE_ROLE) or "")
        meta_width = max(0, bottom.width() - mark_width - (SPACE if mark_width else 0))
        painter.setFont(small)
        painter.setPen(QColor(colors["muted"]))
        painter.drawText(QRect(bottom.left(), bottom.top(), meta_width, bottom.height()),
                         Qt.AlignLeft | Qt.AlignVCenter,
                         small_metrics.elidedText(index.data(META_ROLE) or "", Qt.ElideRight, meta_width))
        painter.restore()

    @staticmethod
    def _paint_mark(painter: QPainter, line: QRect, name: str) -> int:
        """The level mark at the right of the line: Intern blue, Junior green, others grey. Its width, 0 if none."""
        if not name:
            return 0
        font = QFont(painter.font())
        font.setPointSizeF(8.5)
        font.setWeight(QFont.DemiBold)
        metrics = QFontMetrics(font)
        width = metrics.horizontalAdvance(name) + 18
        background, color = style.LEVEL_COLORS.get(name, (style.COLORS["border"], style.COLORS["text"]))
        pill = QRectF(line.right() - width, line.center().y() - (metrics.height() + 4) / 2, width, metrics.height() + 4)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
        painter.setFont(font)
        painter.setPen(QColor(color))
        painter.drawText(pill, Qt.AlignCenter, name)
        return width


def make_job_list() -> QTableWidget:
    """The Found list: one column of cards, no header, no grid; a whole row is selected, one at a time."""
    table = QTableWidget(0, 1)
    table.setObjectName("jobList")  # the style sheet leaves the selection to the cards
    table.horizontalHeader().hide()
    table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(CARD_HEIGHT)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    table.viewport().setAttribute(Qt.WA_Hover)  # a card under the mouse gets a lighter border
    table.setItemDelegate(JobCardDelegate(table))
    return table
