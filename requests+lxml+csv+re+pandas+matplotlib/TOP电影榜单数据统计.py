"""TOP 电影榜单数据统计

读取 csvData/movies.csv 中的豆瓣 Top250 电影数据，完成数据清洗与统计，
并绘制 2x2 子图：
1. 每年上映电影数量变化（折线图）
2. 不同语言电影数量对比（柱状图）
3. 不同类型电影数量对比（柱状图）
4. 各个评分的电影占比（饼图）

运行方式：python TOP电影榜单数据统计.py
输出图片：img/movie_data_statistics.png
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from pandas import DataFrame, Series

# 路径统一以脚本所在目录为基准，避免从其它目录运行时找不到文件
BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "csvData" / "movies.csv"
IMG_DIR = BASE_DIR / "img"
IMG_PATH = IMG_DIR / "movie_data_statistics.png"

# 只读取统计用到的列；'大陆上映日期/首映' 含特殊字符，访问时要用 dataframe['列名']
USECOLS = ["电影名", "年份", "标签", "大陆上映日期/首映", "片长", "评分", "语言"]
# int64 不支持 NaN，年份用可空整型 Int64；评分用 float 便于后续分组统计
DTYPES = {"年份": "Int64", "评分": float}

TAG_SEPARATOR = "，"      # 标签之间的分隔符
MIN_SLICE_RATIO = 0.02    # 饼图中占比低于 2% 的评分合并为“其他”
TITLE = "电影榜单数据统计"


def configure_display() -> None:
    """设置 Pandas 展示选项与 Matplotlib 中文字体。"""
    # 设置最小展示值，40 为前 20 后 20
    pd.set_option("display.min_rows", 40)
    # 设置最大展示值
    pd.set_option("display.max_rows", None)
    # 展示中文
    plt.rcParams["font.sans-serif"] = ["SimHei"]
    # 正常显示负号
    plt.rcParams["axes.unicode_minus"] = False


def load_data(csv_path: Path = CSV_PATH) -> DataFrame:
    """读取 CSV 数据并完成清洗，返回可直接用于统计的 DataFrame。"""
    # nrows 读取行数（前 n 行），usecols 指定读取列，dtype 指定列数据类型
    dataframe = pd.read_csv(csv_path, usecols=USECOLS, dtype=DTYPES)
    return clean_data(dataframe)


def clean_data(dataframe: DataFrame) -> DataFrame:
    """清洗数据：补全缺失年份、前向填充上映日期、按电影名去重。"""
    # 复制一份再修改，避免影响调用方传入的原始数据
    dataframe = dataframe.copy()

    # 1. 缺失值：年份漏抓时，用上映日期的前 4 位补全
    dataframe["年份"] = dataframe["年份"].fillna(
        dataframe["大陆上映日期/首映"].str[:4].astype("Int64")
    )
    # ffill 为前向填充：用上一个非缺失值填充；bfill 为后向填充
    dataframe["大陆上映日期/首映"] = dataframe["大陆上映日期/首映"].ffill()

    # 2. 重复值：同一部电影只保留第一条
    # duplicated() 用于查看重复值，drop_duplicates() 依据 subset 指定的列删除重复值
    return dataframe.drop_duplicates(subset=["电影名"])


def count_by_release_year(dataframe: DataFrame) -> Series:
    """统计每年上映的电影数量（index 为年份，值为电影数）。"""
    return dataframe.groupby("年份")["电影名"].count()


def count_by_language(dataframe: DataFrame) -> Series:
    """统计不同语言的电影数量，按数量降序排列。"""
    return dataframe["语言"].value_counts().sort_values(ascending=False)


def count_by_tag(dataframe: DataFrame, separator: str = TAG_SEPARATOR) -> dict[str, int]:
    """统计不同类型电影的数量；一部电影有多个标签时逐个拆分计数。"""
    tag_count: dict[str, int] = {}
    # dropna 跳过标签缺失的行，astype(str) 保证 split 可用
    for tags in dataframe["标签"].dropna().astype(str).str.split(separator):
        for tag in tags:
            tag_count[tag] = tag_count.get(tag, 0) + 1
    return tag_count


def count_by_rating(dataframe: DataFrame, min_ratio: float = MIN_SLICE_RATIO) -> Series:
    """统计各评分的电影数量，占比低于 min_ratio 的评分合并为“其他”。"""
    rating_count = dataframe.groupby("评分")["评分"].count()

    # 优化显示，合并小数据：loc 按条件过滤出小数据与大数据
    total = rating_count.sum()
    small_score: Series = rating_count.loc[rating_count < total * min_ratio]
    large_score: Series = rating_count.loc[rating_count >= total * min_ratio].copy()

    if not small_score.empty:
        large_score["其他"] = small_score.sum()
    return large_score


def create_figure() -> tuple[Figure, list[Axes]]:
    """创建 2x2 画布，返回画布和扁平化后的子图列表。"""
    # nrows 行数，ncols 列数，figsize 大小，dpi 分辨率
    fig, axes = plt.subplots(nrows=2, ncols=2, figsize=(20, 12), dpi=100)
    # 画布标题：fontsize 字体大小，x 水平位置，y 垂直位置
    fig.suptitle(TITLE, fontsize=19, x=0.5, y=0.97)
    # 调整子图间距：hspace 垂直间距，wspace 水平间距
    fig.subplots_adjust(hspace=0.4, wspace=0.1)
    return fig, list(axes.ravel())


def plot_release_year_trend(ax: Axes, year_count: Series) -> None:
    """绘制每年上映电影数量变化折线图。"""
    # index 为分组后的年份列；区间与笔记本验证结果保持一致，缺失年份补 0
    years = list(range(int(year_count.index.min()), int(year_count.index.max())))
    counts = [int(year_count.get(year, 0)) for year in years]

    ax.plot(years, counts)
    ax.set_title("每年上映电影数量变化", fontsize=15, y=1.05)
    ax.set_xlabel("年份", fontsize=12)
    ax.set_ylabel("电影数量", fontsize=12)
    # 设置 x 轴刻度，每隔 5 年显示一个
    ax.set_xticks(years[::5])
    # 设置 y 轴刻度：range(起始值, 结束值, 步长)
    ax.set_yticks(range(0, max(counts) + 4, 2))
    # 显示网格：linestyle 线型，alpha 透明度
    ax.grid(linestyle="--", alpha=0.5)


def plot_language_bar(ax: Axes, language_count: Series) -> None:
    """绘制不同语言电影数量柱状图。"""
    ax.bar(language_count.index.tolist(), language_count.values.tolist())
    ax.set_title("不同语言电影数量对比", fontsize=15, y=1.05)
    ax.set_xlabel("语言", fontsize=12)
    ax.set_ylabel("电影数量", fontsize=12)
    ax.grid(linestyle="-", alpha=0.5)
    # 设置 x 轴刻度旋转角度，避免语言名称重叠
    ax.tick_params(axis="x", rotation=90)


def plot_tag_bar(ax: Axes, tag_count: dict[str, int]) -> None:
    """绘制不同类型电影数量柱状图。"""
    # width 为柱子宽度
    ax.bar(list(tag_count.keys()), list(tag_count.values()), width=0.6)
    ax.set_title("不同类型电影数量对比", fontsize=15, y=1.05)
    ax.set_xlabel("类型", fontsize=12)
    ax.set_ylabel("电影数量", fontsize=12)
    ax.grid(linestyle="-.", alpha=0.7)
    ax.tick_params(axis="x", rotation=90)
    ax.set_yticks(range(0, max(tag_count.values()) + 5, 10))


def plot_rating_pie(ax: Axes, rating_count: Series) -> None:
    """绘制各评分电影占比饼图，并显示图例。"""
    # autopct 百分比格式，startangle 起始角度，radius 饼图半径
    ax.pie(
        rating_count.values.tolist(),
        labels=rating_count.index.tolist(),
        autopct="%1.1f%%",
        startangle=0,
        radius=1.2,
    )
    ax.set_title("各个评分的电影占比", fontsize=15, y=1.02)
    # 图例：loc 位置，ncol 列数，fontsize 字体大小，bbox_to_anchor 坐标
    ax.legend(loc="lower center", ncol=5, fontsize=10, bbox_to_anchor=(0.5, -0.25))


def save_figure(figure: Figure, img_path: Path = IMG_PATH) -> None:
    """保存图表到指定路径，目录不存在时自动创建。"""
    img_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(img_path)


def main() -> None:
    """程序入口：读取数据 -> 统计 -> 绘图 -> 保存并显示。"""
    configure_display()

    # 加载并清洗数据
    dataframe = load_data()

    # 创建画布与子图
    figure, axes = create_figure()

    # 按四个统计维度分别绘图
    plot_release_year_trend(axes[0], count_by_release_year(dataframe))
    plot_language_bar(axes[1], count_by_language(dataframe))
    plot_tag_bar(axes[2], count_by_tag(dataframe))
    plot_rating_pie(axes[3], count_by_rating(dataframe))

    # 保存图片并显示图表
    save_figure(figure)
    print(f"图表已保存：{IMG_PATH}")
    plt.show()


if __name__ == "__main__":
    main()
