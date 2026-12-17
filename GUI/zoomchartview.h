#ifndef ZOOMCHARTVIEW_H
#define ZOOMCHARTVIEW_H

#include <QtCharts/QChartView>
#include <QScatterSeries>

// 文字渲染配置
struct PointTextConfig {
    QString centerText;   // 中心文字，空则跳过
    QString topText;      // 上方文字
    QString bottomText;   // 下方文字
    QString rightText;    // 右侧文字
    
    QColor color = Qt::black;
    int pointSize = 8;
    bool bold = false;
    bool visible = true;  // 整体可见性
};

class ZoomChartView : public QChartView
{
    Q_OBJECT
public:
    explicit ZoomChartView(QChart *chart, QWidget *parent = nullptr);
    // 外部设置配置后，调用 update() 触发重绘
    void setTextConfig(QScatterSeries *series, int pointIndex, const PointTextConfig &config);
    void clearTextConfigs();

protected:
    void wheelEvent(QWheelEvent *e) override;
    void mousePressEvent(QMouseEvent *e) override;
    void mouseMoveEvent(QMouseEvent *e) override;
    void mouseReleaseEvent(QMouseEvent *e) override;
    void drawForeground(QPainter *painter, const QRectF &rect) override;

private:
    bool m_panning = false;
    QPoint m_lastPos;

    // 辅助画文字的函数
    void drawTextAt(QPainter *painter, const QPointF &pos, const QString &text, double dx, double dy);
    
    // key 的构造：seriesIndex * 100000 + pointIndex（假设每个系列点数 < 100000）
    QHash<QScatterSeries*, QHash<int, PointTextConfig>> m_textConfigs;
    static qint64 makeKey(int si, int pi) { return (qint64)si * 100000 + pi; }
};

#endif // ZOOMCHARTVIEW_H
