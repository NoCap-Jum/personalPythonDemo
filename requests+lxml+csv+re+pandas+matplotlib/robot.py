import requests
from lxml import html

#定义URL
target_url ="https://www.tiobe.com/tiobe-index/"

#发送请求，获取数据
response = requests.get(target_url)

#解析html文本，将其转换为一个文档对象，方便后续的xpath操作，使返回的数据加工成dom树结构，让xpath操作
document = html.fromstring(response.content)

#使用xpath表达式，从文档对象中提取出排名前5的编程语言
#解析表头
th_list=document.xpath("//table[@id='top20']/thead/tr/th/text()")
print(th_list)

#解析表体
tr_list = document.xpath('//table/tbody/tr')
for tr in tr_list[:5]:
    print(tr.xpath('./td/text()'))
