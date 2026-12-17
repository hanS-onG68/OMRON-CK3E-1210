#include "displayer.h"
#include "zoomchartview.h"

#include <QVBoxLayout>
#include <QLabel>
#include <QValueAxis>
#include <QResizeEvent>
#include <cmath>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

// ------------------------------ 构造/析构 ------------------------------
Displayer::Displayer(QWidget *parent)
    : QWidget(parent), mirror_layout(new QHBoxLayout(this))
{
    SetupUI();
}

Displayer::~Displayer() = default;

// ------------------------------ 初始化 ------------------------------
void Displayer::SetupUI()
{
    mirror_layout->setContentsMargins(0, 0, 0, 0);
    mirror_layout->setSpacing(0);
    setLayout(mirror_layout);

    chart = new QChart();
    chart->setBackgroundVisible(false);
    chart->legend()->hide();
    chart->setMargins(QMargins(0, 0, 0, 0));
    chart->layout()->setContentsMargins(0, 0, 0, 0);
    chart->setAnimationOptions(QChart::NoAnimation);

    chartView = new ZoomChartView(chart, this);
    chartView->setRenderHint(QPainter::Antialiasing);
    chartView->setStyleSheet("background: transparent;");
    // ★ 不要再设 WA_TransparentForMouseEvents，否则收不到滚轮事件
    mirror_layout->addWidget(chartView);
}

// ------------------------------ 中心坐标（像素坐标） ------------------------------
void Displayer::GetCenterPositions()
{
    center_position.clear();

    const double centerX = width()  / 2.0;
    const double centerY = height() / 2.0;
    const double d       = std::sqrt(3.0) * hexagon_R;

    center_position.emplace_back(centerX, centerY);   // 索引 0 = 中心

    static const double angles[6] = {
         M_PI / 2.0,     // 上
         M_PI / 6.0,     // 右上
        -M_PI / 6.0,     // 右下
        -M_PI / 2.0,     // 下
        -5 * M_PI / 6.0, // 左下
        -7 * M_PI / 6.0  // 左上
    };
    for (double a : angles)
        center_position.emplace_back(centerX + d * std::cos(a),
                                     centerY + d * std::sin(a));
}

// 像素坐标 → chart 数据坐标（以控件中心为原点，Y 翻转）
// 注意：绘图区铺满后，中心就是 (0,0)，所以直接减半宽半高即可
static inline double toChartX(double px, double cx) { return px - cx; }
static inline double toChartY(double py, double cy) { return cy - py; }

// ------------------------------ 六边形（进 chart） ------------------------------
void Displayer::DrawHexagonsInChart()
{
    for (auto *s : m_hexSeries) {
        chart->removeSeries(s);
        s->deleteLater();
    }
    m_hexSeries.clear();

    const double cx = width()  / 2.0;
    const double cy = height() / 2.0;

    QPen pen(QColor(60, 60, 60));
    pen.setWidthF(2.0);     // 用像素宽（因为坐标单位是像素，见下方说明）

    for (const auto &c : center_position) {
        auto *s = new QLineSeries();
        for (int i = 0; i <= 6; ++i) {                 // i<=6 闭合
            const double a = i * M_PI / 3.0;
            const double px = c.first  + hexagon_R * std::cos(a);
            const double py = c.second + hexagon_R * std::sin(a);
            s->append(toChartX(px, cx), toChartY(py, cy));
        }
        s->setPen(pen);
        chart->addSeries(s);
        m_hexSeries.push_back(s);
    }
}

// ------------------------------ 散点（进 chart) ------------------------------
void Displayer::PlotSensorPositionPoints()
{
    if (center_position.size() < 7) return;

    // ★ 只移除散点，保留六边形
    for (auto *s : sensor_position_series) {
        chart->removeSeries(s);
        s->deleteLater();
    }
    sensor_position_series.clear();

    const double cx = width()  / 2.0;
    const double cy = height() / 2.0;
    const double inner_R = hexagon_R * 0.45;
    const double outer_R = hexagon_R * 0.75;

    for (int m = 1; m <= mirror_count; ++m) {
        const double px = center_position[m].first;
        const double py = center_position[m].second;

        auto *s = new QScatterSeries();                // ★ 无参构造
        s->setMarkerShape(QScatterSeries::MarkerShapeCircle);
        s->setMarkerSize(28.0);
        s->setColor(Qt::red);

        s->append(toChartX(px, cx), toChartY(py, cy)); // 中心点也要转坐标

        for (int i = 0; i < 12; ++i) {
            const double a = i * M_PI / 6.0;
            s->append(toChartX(px + outer_R * std::cos(a), cx),
                      toChartY(py + outer_R * std::sin(a), cy));
            s->append(toChartX(px + inner_R * std::cos(a), cx),
                      toChartY(py + inner_R * std::sin(a), cy));
        }
        chart->addSeries(s);
        sensor_position_series.push_back(s);
    }
}

void Displayer::RefreshAllTexts()
{
    chartView->clearTextConfigs();

    for (int si = 0; si < static_cast<int>(sensor_position_series.size()); ++si) {
        auto *series = sensor_position_series[si];
        
        for (int pi = 0; pi < series->count(); ++pi) {
            PointTextConfig cfg;
            cfg.color = Qt::blue;

            if (pi == 0) {
                // 中心点：显示镜子编号
                cfg.centerText = QString("M%1").arg(si);
                cfg.color = Qt::blue;
                cfg.bold = true;
            } else {
                // 非中心点：根据是内圈还是外圈决定文字
                int sensorIdx = (pi - 1) / 2;  // 0~11
                bool isOuter = ((pi - 1) % 2 == 0);
                
                // 从数据源获取该传感器的实际数据
                // 这里假设 m_sensorData 按 [镜子][传感器] 组织
                // const auto &data = m_sensorData[si][sensorIdx];
                cfg.centerText = QString("O%1").arg(sensorIdx);
                cfg.bottomText = QString("V%1").arg(sensorIdx);
                cfg.rightText = QString("S%1").arg(sensorIdx);
            }

            chartView->setTextConfig(series, pi, cfg);
        }
    }
    
    chartView->update(); // 统一刷新一次
}

// ------------------------------ 建轴（在 rebuild 之后统一调用） ------------------------------
static void RebuildAxes(QChart *chart, double halfW, double halfH)
{
    chart->createDefaultAxes();
    if (auto *ax = qobject_cast<QValueAxis*>(chart->axes(Qt::Horizontal).value(0))) {
        ax->setRange(-halfW, halfW);
        ax->setVisible(false);
        ax->setLabelsVisible(false);
        ax->setGridLineVisible(false);
    }
    if (auto *ay = qobject_cast<QValueAxis*>(chart->axes(Qt::Vertical).value(0))) {
        ay->setRange(-halfH, halfH);
        ay->setVisible(false);
        ay->setLabelsVisible(false);
        ay->setGridLineVisible(false);
    }
}

// ------------------------------ 尺寸变化：统一重建 ------------------------------
void Displayer::resizeEvent(QResizeEvent *e)
{
    QWidget::resizeEvent(e);
    if (width() <= 0 || height() <= 0) return;

    GetCenterPositions();                                // 1. 算中心
    DrawHexagonsInChart();                               // 2. 六边形进 chart
    PlotSensorPositionPoints();                          // 3. 散点进 chart
    RebuildAxes(chart, width() / 2.0, height() / 2.0);   // 4. 最后统一建轴
    chart->setPlotArea(QRectF(0, 0, width(), height()));

    RefreshAllTexts(); 
}

// ------------------------------ 其它 ------------------------------
void Displayer::PlotControlPanel() {}
void Displayer::PlotMotorStatusPoints() {}
