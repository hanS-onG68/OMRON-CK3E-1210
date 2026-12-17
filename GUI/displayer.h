#ifndef DISPLAYER_H
#define DISPLAYER_H

#include <QWidget>
#include <QPointF>
#include <QGraphicsLayout>
#include <vector>
#include <QtCharts/QChart>
#include <QtCharts/QLineSeries>
#include <QtCharts/QScatterSeries>
#include <QGraphicsSimpleTextItem>

class QHBoxLayout;
class ZoomChartView;

class Displayer : public QWidget
{
    Q_OBJECT
public:
    explicit Displayer(QWidget *parent = nullptr);
    ~Displayer() override;

protected:
    void resizeEvent(QResizeEvent *e) override;

private:
    void SetupUI();
    void GetCenterPositions();
    void DrawHexagonsInChart();        // 六边形
    void PlotSensorPositionPoints();   // 散点
    void PlotControlPanel();
    void PlotMotorStatusPoints();
    void DrawTextsInChart();
    void AddTextItem(const QPointF &scenePos, const QString &text, double dx, double dy);
    void RefreshAllTexts();

    static constexpr double hexagon_R   = 100.0;  // 像素当量
    static constexpr int    mirror_count = 6;

    QHBoxLayout    *mirror_layout = nullptr;
    QChart         *chart         = nullptr;
    ZoomChartView  *chartView     = nullptr;

    std::vector<std::pair<double, double>> center_position;

    std::vector<QLineSeries*>    m_hexSeries;            // 六边形
    std::vector<QScatterSeries*> sensor_position_series; // 散点
    std::vector<QGraphicsSimpleTextItem*> m_textItems;   // 文字对象

    double m_scale = 1.0;   // 保留，但不再用 paintEvent
};

#endif
