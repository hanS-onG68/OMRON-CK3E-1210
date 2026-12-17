#include "zoomchartview.h"

#include <QValueAxis>
#include <QWheelEvent>
#include <QMouseEvent>
#include <QChart>
#include <QPainter>

ZoomChartView::ZoomChartView(QChart *chart, QWidget *parent)
    : QChartView(chart, parent)
{
    setMouseTracking(true);
    setRenderHint(QPainter::Antialiasing);
    setFrameShape(QFrame::NoFrame);
    setDragMode(QGraphicsView::NoDrag);   // 自己处理拖拽
}

void ZoomChartView::wheelEvent(QWheelEvent *e)
{
    QChart *c = chart();
    if (!c) { e->ignore(); return; }

    auto *ax = qobject_cast<QValueAxis *>(c->axes(Qt::Horizontal).value(0));
    auto *ay = qobject_cast<QValueAxis *>(c->axes(Qt::Vertical).value(0));
    if (!ax || !ay) { e->ignore(); return; }

    const double factor = (e->angleDelta().y() > 0) ? (1.0 / 1.15) : 1.15;
    const QPointF anchor = c->mapToValue(e->position());

    auto zoomAxis = [factor](QValueAxis *axis, double anchorVal) {
        const double lo = axis->min();
        const double hi = axis->max();
        axis->setRange(anchorVal + (lo - anchorVal) * factor,
                       anchorVal + (hi - anchorVal) * factor);
    };

    zoomAxis(ax, anchor.x());
    zoomAxis(ay, anchor.y());
    e->accept();
}

void ZoomChartView::mousePressEvent(QMouseEvent *e)
{
    if (e->button() == Qt::LeftButton) {
        m_panning = true;
        m_lastPos = e->pos();
        setCursor(Qt::ClosedHandCursor);
        e->accept();
        return;
    }
    QChartView::mousePressEvent(e);
}

void ZoomChartView::mouseMoveEvent(QMouseEvent *e)
{
    if (!m_panning) { QChartView::mouseMoveEvent(e); return; }

    QChart *c = chart();
    if (!c) return;
    auto *ax = qobject_cast<QValueAxis *>(c->axes(Qt::Horizontal).value(0));
    auto *ay = qobject_cast<QValueAxis *>(c->axes(Qt::Vertical).value(0));
    if (!ax || !ay) return;

    const QPoint delta = e->pos() - m_lastPos;
    m_lastPos = e->pos();

    const double unitsPerPxX = (ax->max() - ax->min()) / width();
    const double unitsPerPxY = (ay->max() - ay->min()) / height();

    const double dx = delta.x() * unitsPerPxX;
    const double dy = delta.y() * unitsPerPxY;

    ax->setRange(ax->min() - dx, ax->max() - dx);
    ay->setRange(ay->min() + dy, ay->max() + dy);

    e->accept();
}

void ZoomChartView::mouseReleaseEvent(QMouseEvent *e)
{
    if (m_panning) {
        m_panning = false;
        unsetCursor();
        e->accept();
        return;
    }
    QChartView::mouseReleaseEvent(e);
}

void ZoomChartView::drawForeground(QPainter *painter, const QRectF &rect)
{
    QChartView::drawForeground(painter, rect);
    if (!chart()) return;

    painter->setRenderHint(QPainter::TextAntialiasing);
    
    for (auto seriesIt = m_textConfigs.constBegin(); seriesIt != m_textConfigs.constEnd(); ++seriesIt) {
        QScatterSeries *series = seriesIt.key();
        if (!series->isVisible()) continue;

        const auto &pointMap = seriesIt.value();
        for (auto pointIt = pointMap.constBegin(); pointIt != pointMap.constEnd(); ++pointIt) {
            int pi = pointIt.key();
            const PointTextConfig &cfg = pointIt.value();
            
            if (!cfg.visible || pi >= series->count()) continue;

            // ★ 修正：原来这里写成了 series->at(i)，改为 pi
            QPointF scenePos = chart()->mapToPosition(series->at(pi), series);

            QFont font = painter->font();
            font.setPointSize(cfg.pointSize);
            font.setBold(cfg.bold);
            painter->setFont(font);
            painter->setPen(cfg.color);

            if (!cfg.centerText.isEmpty()) drawTextAt(painter, scenePos, cfg.centerText, 0, 0);
            if (!cfg.topText.isEmpty())    drawTextAt(painter, scenePos, cfg.topText, 0, -15);
            if (!cfg.bottomText.isEmpty()) drawTextAt(painter, scenePos, cfg.bottomText, 0, 15);
            if (!cfg.rightText.isEmpty())  drawTextAt(painter, scenePos, cfg.rightText, 15, 0);
        }
    }
}

void ZoomChartView::drawTextAt(QPainter *painter, const QPointF &pos, 
                               const QString &text, double dx, double dy)
{
    QRectF textRect = painter->boundingRect(QRectF(), Qt::AlignCenter, text);
    QPointF target = pos + QPointF(dx, dy);
    QRectF drawRect(target.x() - textRect.width() / 2.0, 
                    target.y() - textRect.height() / 2.0,
                    textRect.width(), textRect.height());
    painter->drawText(drawRect, Qt::AlignCenter, text);
}

void ZoomChartView::setTextConfig(QScatterSeries *series, int pointIndex, const PointTextConfig &config)
{
    if (series) m_textConfigs[series][pointIndex] = config;
}

void ZoomChartView::clearTextConfigs()
{
    m_textConfigs.clear();
}