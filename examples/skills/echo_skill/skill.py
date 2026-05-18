SKILL = {
    "name": "echo",
    "description": "示例 skill：复述用户输入，用于验证本地 skill 加载流程。",
}


def run(query, context):
    pet_name = context.get("pet_name") or "未命名"
    return f"{pet_name} 通过 echo skill 收到：{query}"
