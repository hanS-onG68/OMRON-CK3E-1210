#include <iostream>
#include <QApplication>
#include "displayer.h"

using std::cout;
using std::endl;


int main(int argc, char *argv[]) {
    QApplication app(argc, argv);
    Displayer w;
    w.setWindowTitle("Mirror Displayer");
    w.show();
    return app.exec();

}