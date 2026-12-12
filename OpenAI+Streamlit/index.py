import streamlit as st
import os
from openai import OpenAI
import json
from datetime import datetime

# 设置页面配置
st.set_page_config(
    page_title="AI 智能伴侣",
    page_icon="🤖",
    # 布局，wide表示宽屏模式
    layout="wide",
    # 侧边栏状态，expanded表示展开
    initial_sidebar_state="expanded",
    # 菜单栏设置
    menu_items={}
)

# 生成会话标识函数
def generate_session_id():
    # 获取当前时间,strftime表示时间格式化
    return datetime.now().strftime("%Y-%m-%d %H-%M-%S")

# 保存当前会话信息的函数
def save_session():
    if st.session_state.current_session:
        # 构建新的会话对象
        session_data = {
            "current_session": st.session_state.current_session,
            "nick_name": st.session_state.nick_name,
            "nature": st.session_state.nature,
            "messages": st.session_state.messages
        }

        # 如果sessions目录不存在则创建
        if not os.path.exists("sessions"):
            os.mkdir("sessions")
        # 保存会话数据
        with open(f"sessions/{st.session_state.current_session}.json", "w", encoding="utf-8") as f:
            # ensure_ascii=False表示不转义非ASCII字符，写入中文字符必须的配置。indent=2表示缩进为2个空格(格式化)
            json.dump(session_data, f, ensure_ascii=False, indent=2)# JSON方法dump用来写入内容进文件

# 加载所有的会话信息的函数
def load_sessions():
    sessions_list = []
    if os.path.exists("sessions"): # 判断sessions目录是否存在
        for filename in os.listdir("sessions"): # listdir表示获取目录下的所有文件和文件夹返回列表
            if filename.endswith(".json"):
                #session_id = filename.replace(".json", "")# 去掉.json后缀
                sessions_list.append(filename[:-5])# filename[:-5] 去掉.json后缀,字符串切片
    sessions_list.sort(reverse=True)# 排序，表示降序排序，没有返回值
    return sessions_list
# 加载指定会话信息的函数
def load_session(session_name):
    try:
        if os.path.exists(f"sessions/{session_name}.json"):
            # 读取会话数据
            with open(f"sessions/{session_name}.json", "r", encoding="utf-8") as f:
                session_data = json.load(f)  # JSON方法load用来读取内容
                st.session_state.current_session = session_name
                st.session_state.nick_name = session_data["nick_name"]
                st.session_state.nature = session_data["nature"]
                st.session_state.messages = session_data["messages"]
    except Exception as e:
        st.error(f"加载会话错误", icon="⚠️")

# 删除指定会话信息的函数
def delete_session(session_name):
    try:
        if os.path.exists(f"sessions/{session_name}.json"):
            os.remove(f"sessions/{session_name}.json")
            #如果删除的是当前会话，则删除后重新生成一个会话更新消息列表
            if session_name == st.session_state.current_session:
                st.session_state.current_session = generate_session_id()
                st.session_state.messages = []
    except Exception as e:
        st.error(f"删除会话错误", icon="⚠️")

sys_prompt = """
    你叫%s，现在是用户的真实伴侣，请完全代入伴侣角色。
    规则：
        1. 每次只回1条消息
        2. 禁止任何场景或状态描述性文字
        3.匹配用户的语言
        4. 回复简短，像微信聊天一样
        5.有需要的活可以用♥★等emoji表情
        6. 用符合伴侣性格的方式对话
        7.回复的内容，要充分体现伴侣的性格特征
    伴侣性格：
        - %s
    你必须严格遵守上述规则来回复用户。
"""

# 创建与AI大模型交互的客户端对象
client = OpenAI(api_key=os.environ["DeepSeek_API_KEY"], base_url="https://maas.qianwenaiapi.com/compatible-mode/v1")

# 初始化会话信息,session_state用于保存会话信息，session_state是Streamlit提供的用于保存会话状态的字典
if "messages" not in st.session_state:
    st.session_state.messages = []
if "nick_name" not in st.session_state:
    st.session_state.nick_name = "小甜甜"
if "nature" not in st.session_state:
    st.session_state.nature = "活泼开朗的东北姑娘"
if "current_session" not in st.session_state:
    st.session_state.current_session = generate_session_id()

# 左侧边栏
with st.sidebar:  # with:streamlit中的上下文管理器
    st.subheader("AI控制面板")
    # 保存当前会话并新建会话
    if st.button("新建会话",icon="✏️",width="stretch"):
        # 1. 保存当前会话信息
        save_session()

        #2. 创建新的会话
        if st.session_state.messages:
            st.session_state.messages = []
            st.session_state.current_session = generate_session_id()
            save_session()
            #st.rerun()  # 重新运行页面现在不需要了

    # 历史会话
    st.write("历史会话")
    sessions_list = load_sessions()
    for session in sessions_list:
        col1, col2 = st.columns([0.8,0.2]) # 创建两列，比例为8:2，columns实现一行分几列，数组分百分比，传int平均分，返回组件
        with col1:
            # 加载会话信息             #key是唯一标识，组件要是没有唯一标识意味着为同一组件，没有key就依靠value值作为标识
            # 三元运算符：条件为True时取if前的值，条件为False时取else后的值，语法：值1 if 条件 else 值2
            if st.button(session, width="stretch",icon="📝", key=f"load_{session}", type="primary" if session==st.session_state.current_session else "secondary"):
                load_session(session)
                st.rerun()
        with col2:
            # 删除会话        #if 按钮 就是点击了为True，反之Flase      # help属性为指针在上面显示文字
            if st.button("", width="stretch",icon="❌", key=f"del_{session}", help="删除会话"):
                delete_session(session)
                st.rerun()

    # 分割线
    st.divider()

    # 伴侣设置
    nick_name = st.text_input("伴侣名称", value=st.session_state.nick_name, placeholder="请输入伴侣名称")
    if nick_name:
        st.session_state.nick_name = nick_name
    nature = st.text_area("伴侣性格",st.session_state.nature, placeholder="请输入伴侣性格")
    if nature:
        st.session_state.nature = nature

st.logo("logo.png")

st.title("AI 智能伴侣")

st.text(f"会话名称: {st.session_state.current_session}")

# 遍历会话信息并显示会话信息在页面上
for message in st.session_state.messages: # { "role": "user", "content": "Hello!" }
    st.chat_message(message["role"]).write(message["content"])

# 创建一个输入框，用于输入问题
prompt = st.chat_input("请输入您的问题")
if prompt:# 字符串会自动转换为布尔值，非空字符串为True
    st.chat_message("user").write(prompt)
    # 保存用户的提示词
    st.session_state.messages.append({"role": "user", "content": prompt})

    # 调用AI大模型,与AI大模型进行交互（参数）
    response = client.chat.completions.create(
        model="qwen-plus",
        messages=[
            {"role": "system", "content": sys_prompt%(st.session_state.nick_name, st.session_state.nature)},
            *st.session_state.messages
        ],
        stream=True
    )
    # 静态输出大模型的回复
    # st.chat_message("assistant").write(response.choices[0].message.content)

    # 流式输出大模型的回复
    response_message=st.empty() # 创建一个空的组件用于显示大模型的回复
    full_response = ""
    for chunk in response: # 遍历响应
        if chunk.choices[0].delta.content is not None: # 如果有内容
            content = chunk.choices[0].delta.content # 获取内容
            full_response += content
            response_message.chat_message("assistant").write(full_response)

    # 保存大模型的回复
    st.session_state.messages.append({"role": "assistant", "content": full_response})
    # 保存会话信息
    save_session()
