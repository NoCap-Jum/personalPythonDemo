import os
import random
import re
import time

import requests
import csv
from lxml import html

# 常量地址
TMDB_TOP_URL = "https://movie.douban.com/top250"#第一页地址，包含25部电影


# 请求头，模拟浏览器访问，绕过豆瓣反爬
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://movie.douban.com/",
}

# 详情页需要登录态：浏览器登录豆瓣后，F12 -> Application -> Cookies 复制下面两个值填入
COOKIES = {
    "dbcl2": "298337215:aP0y77cfbh4",
    "ck": "lErG",
}


def get_year(year_nodes):
    movie_year = year_nodes[0].strip() if year_nodes else ""
    return movie_year.replace("(", "").replace(")", "")


def get_publish_data(date_nodes):
    movie_date = date_nodes[0].strip() if date_nodes else "" # 2002-01-26(中国大陆)
    # 使用正则表达式清洗数据，匹配不到时返回空字符串，避免 None.group() 报错
    match = re.search(r'\d{4}-\d{2}-\d{2}', movie_date)

    return match.group() if match else ""

def get_name(movie_name):
    # \S+ 匹配一个或多个非空白字符，空白字符包括空格、制表符、换行符等
    match = re.match(r'\S+', movie_name)
    return match.group() if match else ""


def get_language(language_nodes):
    movie_language = language_nodes[0].strip() if language_nodes else ""
    # 按 / 切分，每段去掉首尾空格，再用中文逗号连接，得到 “英语，法语” 这种干净格式
    # parts = [part.strip() for part in movie_language.split("/") if part.strip()]
    # return "，".join(parts)
    # 只获取第一个语言，用正则表达式查找
    movie_language = re.match(r'\w+', movie_language).group()
    return movie_language


def get_country(country_nodes):
    movie_country = country_nodes[0].strip() if country_nodes else ""
    # movie_language.split("/")，用斜杠 / 把字符串切开。例：普通话 / 英语 / 切成列表 ['普通话 ', ' 英语', '']
    # if part.strip()，过滤掉空字符串，空的直接丢掉。
    parts = [part.strip() for part in movie_country.split("/") if part.strip()]
    return "，".join(parts)

def get_movie_info(movie_path):
    print(f"发送请求{movie_path}，获取详情页数据。。。")
    try:
        # 1.发送请求，获取详情页
        movie_response = requests.get(movie_path, headers=HEADERS, cookies=COOKIES, timeout=10)
        # 418/403 等说明被反爬拦截，直接返回，避免解析空壳页
        if movie_response.status_code != 200:
            print(f"详情页被拦截: status_code={movie_response.status_code}, url={movie_path}")
            return []
        # 2.解析详情页数据，获取电影详情信息
        movie_document = html.fromstring(movie_response.text)
        name_nodes = movie_document.xpath('//*[@id="content"]/h1/span[1]/text()')
        score_nodes = movie_document.xpath('//*[@id="interest_sectl"]/div[1]/div[2]/strong/text()')
        movie_tags = movie_document.xpath('//*[@id="info"]/span[@property="v:genre"]/text()')
        year_nodes = movie_document.xpath('//*[@id="content"]/h1/span[@class="year"]/text()')
        date_nodes = movie_document.xpath('//*[@id="info"]/span[@property="v:initialReleaseDate"][1]/@content')
        movie_costtime = movie_document.xpath('//*[@id="info"]/span[@property="v:runtime"][1]/@content')
        # 这类“标签span + 裸文本”结构，用“语言:”标签文字做锚点，取后面紧跟的文本节点，不受字段增减影响
        # and contains(text(), "语言")：并且这个 span 里面文字包含语言，/following-sibling::text()：取它后面同级的文本节点
        language_nodes = movie_document.xpath('//*[@id="info"]//span[@class="pl" and contains(text(), "语言")]/following-sibling::text()[1]')
        country_nodes = movie_document.xpath('//*[@id="info"]//span[@class="pl" and contains(text(), "制片国家/地区")]/following-sibling::text()[1]')
        # 这句话用来判断是否拿到数据，如果拿到数据则取第一个数据，否则取空字符串# strip是用来去除字符串两端的空格和换行符等符号
        movie_name = name_nodes[0].strip() if name_nodes else ""
        movie_score = score_nodes[0].strip() if score_nodes else ""
        # 判断是否拿到数据，如果没拿到数据则打印提示信息
        if not movie_name:
            print(f"未解析到内容，可能 Cookie 失效或被限流: {movie_path}")
        # 返回电影详情-字典
        movie_info = {
            "电影名": get_name(movie_name),
            "年份": get_year(year_nodes),
            # join是用来连接字符串的，"，".join(tags_nodes)表示用"，"连接tags_nodes列表中的所有元素
            "标签": "，".join(movie_tags) if movie_tags else "",
            "大陆上映日期/首映": get_publish_data(date_nodes),
            "片长": movie_costtime[0].strip() if movie_costtime else "",
            "评分": movie_score,
            "语言": get_language(language_nodes),
            "制片国家/地区": get_country(country_nodes),
        }
        return movie_info
    except requests.RequestException as e:
        print(f"请求异常: {e}, url={movie_path}")
        return None


def save_allMovies(all_movies):
    # open() 不会自动建目录，先创建 csvData（exist_ok=True 表示已存在不报错）
    os.makedirs("csvData", exist_ok=True)
    # 打开文件，不自动换行,避免写入数据时多空行
    with open("csvData/movies.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["电影名","年份","标签","大陆上映日期/首映","片长","评分","语言","制片国家/地区"])
        # csv组件的写入表头
        writer.writeheader()
        # 遍历所有电影并写入文件
        for movie in all_movies:
            writer.writerow(movie)
        # # 用writerows批量写入多行数据
        # writer.writerows(all_movies)


def main():
    # 存储所有电影信息
    all_movies = []
    # 循环获取每页电影数据
    for page in range(1,11):
        if page == 1:
            # 发送请求返回榜单数据, timeout=10表示10秒内未返回则取消请求
            response = requests.get(TMDB_TOP_URL, headers=HEADERS, timeout=10)
        else:
            response = requests.get(TMDB_TOP_URL + f"?start={(page-1)*25}&filter=", headers=HEADERS, timeout=10)
        print("发送请求，获取榜单页数据。。。")

        # 2.解析数据，获得电影列表
        document = html.fromstring(response.text)
        movie_list = document.xpath('//*[@id="content"]/div/div[1]/ol/li')
        # 3.遍历电影列表，获取电影详情
        for movie in movie_list:
            # 电影详情页链接
            movie_path = movie.xpath('./div/div[1]/a/@href')
            # 发送请求获取电影详情
            movie_info = get_movie_info(movie_path[0])
            if movie_info:
                all_movies.append(movie_info)
            # 限速：随机等待，降低连续请求触发反爬的概率
            time.sleep(random.uniform(1, 4))
    #保存数据，保存为csv文件
    print("保存数据，保存为csv文件。。。")
    save_allMovies(all_movies)

if __name__ == "__main__":
    main()
