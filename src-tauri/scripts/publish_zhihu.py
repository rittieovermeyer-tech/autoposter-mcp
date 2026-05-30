import sys
import json
import asyncio
import os
import time
import re
from playwright.async_api import async_playwright


async def check_risk_verification(page, step_name):
    """检测并等待知乎安全风控/验证码弹窗完成（支持全 Frame 扫描）"""
    risk_selectors = [
        ".Captcha",
        ".captcha-dialog",
        ".geetest_holder",
        "iframe[src*='captcha']",
        "iframe[src*='geetest']",
        ".bili-dialog-box"  # 备用通用名
    ]
    risk_texts = ["请通过安全验证", "拖动滑块", "安全验证", "输入验证码", "滑动验证"]

    has_risk = False
    triggered_by = ""

    # 1. 快速检查是否触发风控（扫描所有 Frame）
    targets = [page] + page.frames
    for target in targets:
        for sel in risk_selectors:
            try:
                loc = target.locator(sel).first
                if await loc.is_visible():
                    has_risk = True
                    triggered_by = f"frame({target.name or target.url}) selector: {sel}"
                    break
            except Exception:
                pass
        if has_risk:
            break

        for text in risk_texts:
            try:
                loc = target.get_by_text(text).first
                if await loc.is_visible():
                    has_risk = True
                    triggered_by = f"frame({target.name or target.url}) text: {text}"
                    break
            except Exception:
                pass
        if has_risk:
            break

    # 2. 如果触发风控，在终端输出提示并循环等待用户手动解决
    if has_risk:
        print(json.dumps({
            "status": "running",
            "percent": 93,
            "message": f"【风控拦截】检测到知乎触发安全验证（触发源: {triggered_by}）。已拉起浏览器，请在弹出的窗口中手动完成验证（如拖动滑块或输入验证码），系统将自动继续发布..."
        }))
        sys.stdout.flush()

        # 循环等待验证通过（即所有 Frame 中的风控元素完全消失）
        max_wait_seconds = 180  # 最多等待 3 分钟
        for i in range(int(max_wait_seconds / 2)):
            await asyncio.sleep(2)
            
            still_risk = False
            current_targets = [page] + page.frames
            for target in current_targets:
                for sel in risk_selectors:
                    try:
                        loc = target.locator(sel).first
                        if await loc.is_visible():
                            still_risk = True
                            break
                    except Exception:
                        pass
                if still_risk:
                    break

                for text in risk_texts:
                    try:
                        loc = target.get_by_text(text).first
                        if await loc.is_visible():
                            still_risk = True
                            break
                    except Exception:
                        pass
                if still_risk:
                    break

            if not still_risk:
                print(json.dumps({
                    "status": "running",
                    "percent": 94,
                    "message": "检测到安全验证已通过，继续发布流程..."
                }))
                sys.stdout.flush()
                await asyncio.sleep(2)
                return

        # 如果超时，则报错退出
        raise Exception(f"安全验证超时，未能在 {max_wait_seconds} 秒内完成人工验证。")


async def close_popups(page):
    """自动关闭任何新手引导/提示弹窗/Cookie政策声明等"""
    pop_selectors = [
        ".Modal-closeButton",
        ".Button.Modal-closeButton",
        "button[aria-label='Close']",
        ".guide-close"
    ]
    for sel in pop_selectors:
        try:
            loc = page.locator(sel).first
            if await loc.is_visible():
                print(f"自动点击关闭新手引导/弹窗: {sel}")
                await loc.click(force=True, timeout=2000)
                await asyncio.sleep(0.5)
        except Exception:
            pass


def build_zhihu_text(title, content, tags):
    """拼接知乎文案（标题 + 正文 + #话题#）并截断"""
    full_text = ""
    if title.strip():
        full_text += f"【{title.strip()}】\n"
    full_text += content.strip()
    if tags:
        tag_text = " ".join([f"#{t.strip()}#" for t in tags if t.strip()])
        if tag_text:
            full_text += f"\n{tag_text}"
            
    # 知乎想法最大支持 2000 字
    if len(full_text) > 2000:
        full_text = full_text[:1997] + "..."
    return full_text


async def publish():
    # 1. 读取 Rust 注入的 task 配置
    if 'task' not in globals():
        print(json.dumps({
            "status": "failed",
            "percent": 100,
            "message": "未能从全局上下文中读取到注入的 task 数据！"
        }))
        sys.stdout.flush()
        sys.exit(1)

    meta = globals()['task']

    cookies_json = meta.get('cookie', '[]')
    title = meta.get('title', '')
    content = meta.get('content', '')
    tags = meta.get('tags', [])
    media_files = meta.get('media_files', [])

    try:
        cookies = json.loads(cookies_json)
    except Exception as e:
        print(json.dumps({
            "status": "failed",
            "percent": 100,
            "message": f"Cookies JSON 解析失败: {str(e)}"
        }))
        sys.stdout.flush()
        sys.exit(1)

    # 提取图片路径（知乎想法仅支持图文或纯文本分流，暂不支持混排视频）
    images = [f for f in media_files if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp'))]
    full_text = build_zhihu_text(title, content, tags)

    print(json.dumps({
        "status": "running",
        "percent": 10,
        "message": f"内容解析完成。想法字数 {len(full_text)} 字。正在启动 Playwright 浏览器..."
    }))
    sys.stdout.flush()

    async with async_playwright() as p:
        print(json.dumps({
            "status": "running",
            "percent": 25,
            "message": "正在启动 Chromium 浏览器..."
        }))
        sys.stdout.flush()

        browser = await p.chromium.launch(
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ]
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            locale="zh-CN",
        )

        # 注入防自动化检测脚本
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
            Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh'] });
        """)

        # 注入 Cookie 
        playwright_cookies = []
        for c in cookies:
            clean_c = {
                "name": c.get("name"),
                "value": c.get("value"),
                "domain": c.get("domain"),
                "path": c.get("path", "/")
            }
            if "expires" in c:
                clean_c["expires"] = c["expires"]
            if "httpOnly" in c:
                clean_c["httpOnly"] = c["httpOnly"]
            if "secure" in c:
                clean_c["secure"] = c["secure"]
            if "sameSite" in c:
                clean_c["sameSite"] = c["sameSite"]
            playwright_cookies.append(clean_c)

        await context.add_cookies(playwright_cookies)
        page = await context.new_page()

        # 注册网络拦截，用来截获新想法的 ID (pins API 会回传包含想法 ID 的 JSON)
        captured_pin_ids = []

        async def handle_response(response):
            url = response.url
            if "zhihu.com" in url and ("pin" in url or "feed" in url or "moment" in url):
                try:
                    text = await response.text()
                    # 匹配长度为 15-20 位的全数字 ID
                    matches = re.findall(r'"(?:id|pin_id|id_str)"\s*:\s*"?(\d+)"?', text)
                    for m in matches:
                        if len(m) >= 15:
                            captured_pin_ids.append((url, m))
                except Exception:
                    pass

        page.on("response", handle_response)

        try:
            target_url = "https://www.zhihu.com/"
            print(json.dumps({
                "status": "running",
                "percent": 40,
                "message": f"已注入 Cookies，正在打开知乎首页: {target_url}..."
            }))
            sys.stdout.flush()

            await page.goto(target_url, wait_until="domcontentloaded")
            await asyncio.sleep(6)
            await check_risk_verification(page, "打开首页")

            # 校验登录状态
            if "login" in page.url or "signin" in page.url:
                raise Exception("登录校验失败：知乎登录态已失效，请重新绑定。")

            print(json.dumps({
                "status": "running",
                "percent": 55,
                "message": "成功登录知乎，正在定位想法编辑区..."
            }))
            sys.stdout.flush()

            # 关闭各类覆盖的新手引导
            await close_popups(page)

            # 调试：打印所有 textarea 和输入框信息
            print("=== [调试] 开始扫描页面输入框 ===")
            textareas = await page.locator("textarea").all()
            for idx, ta in enumerate(textareas):
                ph = await ta.get_attribute("placeholder") or ""
                cl = await ta.get_attribute("class") or ""
                vis = await ta.is_visible()
                print(f"Textarea {idx}: placeholder='{ph}', class='{cl}', visible={vis}")
            
            divs = await page.locator("div[contenteditable='true']").all()
            for idx, dv in enumerate(divs):
                cl = await dv.get_attribute("class") or ""
                vis = await dv.is_visible()
                print(f"Editable Div {idx}: class='{cl}', visible={vis}")
            print("=== [调试] 输入框扫描结束 ===")

            # 寻找“写想法”或者“分享”入口并点击
            # 网页版知乎首页通常有一个“写想法”Tab或按钮，或者是一个 placeholder 包含“分享你的想法”的输入框
            editor_trigger = None
            
            # 优先尝试点击“分享此刻的想法...”占位区域以展开编辑器
            for text_val in ["分享此刻的想法...", "分享此刻的想法", "写想法"]:
                try:
                    loc = page.get_by_text(text_val).first
                    if await loc.is_visible():
                        print(f"找到并点击想法占位框/触发源: {text_val}")
                        await loc.click()
                        await asyncio.sleep(2)
                        editor_trigger = loc
                        break
                except Exception:
                    pass

            if not editor_trigger:
                triggers = [
                    "button:has-text('写想法')",
                    "span:has-text('写想法')",
                    "div:has-text('写想法')",
                    "textarea[placeholder*='想法']",
                    "textarea[placeholder*='分享']",
                    "[class*='PinPublisher']",
                    "[class*='PinPublisher-editor']",
                ]
                for trigger_sel in triggers:
                    try:
                        loc = page.locator(trigger_sel).first
                        if await loc.is_visible():
                            print(f"找到并点击想法发布触发源 (选择器): {trigger_sel}")
                            await loc.click()
                            await asyncio.sleep(2)
                            editor_trigger = loc
                            break
                    except Exception:
                        pass

            # 展开后再次扫描输入框进行调试
            print("=== [调试] 点击后重新扫描页面输入框 ===")
            divs = await page.locator("div[contenteditable='true']").all()
            for idx, dv in enumerate(divs):
                cl = await dv.get_attribute("class") or ""
                vis = await dv.is_visible()
                print(f"Editable Div {idx}: class='{cl}', visible={vis}")
            print("=== [调试] 点击后输入框扫描结束 ===")

            # 定位知乎想法富文本输入框 (ProseMirror)
            editor = None
            editor_selectors = [
                "div.ProseMirror[contenteditable='true']",
                "div[role='textbox']",
                ".PinPublisher-editor div[contenteditable='true']",
                ".PinPublisher div[contenteditable='true']",
                "textarea[placeholder*='想法']",
                "textarea[placeholder*='分享']",
                "div.Editable-content"
            ]
            for sel in editor_selectors:
                try:
                    loc = page.locator(sel).first
                    if await loc.is_visible():
                        editor = loc
                        break
                except Exception:
                    pass

            if not editor:
                # 再次调试截图
                await page.screenshot(path="/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/zhihu_debug_screenshot.png")
                raise Exception("无法定位到知乎想法编辑器输入框")

            # 输入文案
            await editor.click()
            await asyncio.sleep(0.5)
            # 全选清空默认占位符或旧文本
            await page.keyboard.press("Meta+a")
            await asyncio.sleep(0.2)
            await page.keyboard.press("Backspace")
            await asyncio.sleep(0.2)
            # 模拟按键键入正文
            await editor.press_sequentially(full_text, delay=30)
            await asyncio.sleep(1.5)

            await check_risk_verification(page, "正文录入")

            # 上传图片
            if images:
                print(json.dumps({
                    "status": "running",
                    "percent": 70,
                    "message": f"检测到图文稿件，正在上传 {len(images[:9])} 张图片素材..."
                }))
                sys.stdout.flush()

                # 定位文件上传 Input
                await page.wait_for_selector('input[type="file"]', state="attached", timeout=10000)
                file_input = page.locator('input[type="file"]').first

                # 验证图片并上传
                valid_images = [img for img in images[:9] if os.path.exists(img)]
                if not valid_images:
                    raise FileNotFoundError("指定的本地图片素材均不存在！")

                await file_input.set_input_files(valid_images)
                # 等待缩略图和上传完成
                await asyncio.sleep(8)
                await check_risk_verification(page, "图片上传")

            # 点击发布按钮
            print(json.dumps({
                "status": "running",
                "percent": 88,
                "message": "内容及素材准备就绪，正在点击发布想法..."
            }))
            sys.stdout.flush()

            publish_btn = None
            btn_selectors = [
                "button.PinPublisher-publishButton",
                "button:has-text('发布')",
                "button[class*='PublishButton']",
                ".PinPublisher-publish button"
            ]
            for sel in btn_selectors:
                try:
                    loc = page.locator(sel).first
                    if await loc.is_visible():
                        publish_btn = loc
                        break
                except Exception:
                    pass

            if publish_btn:
                # 等待按钮解除 disabled
                for _ in range(10):
                    disabled = await publish_btn.get_attribute("disabled")
                    if disabled is None:
                        break
                    await asyncio.sleep(1)

                await publish_btn.click()
                print(json.dumps({
                    "status": "running",
                    "percent": 94,
                    "message": "已点击发布按钮，正在等待状态同步..."
                }))
                sys.stdout.flush()
                await asyncio.sleep(6) # 稍微等待让接口彻底处理完
            else:
                raise Exception("无法定位到知乎『发布』想法按钮")

            await check_risk_verification(page, "发布后校验")

            # ======================== 提取发布结果 ========================
            publish_url = "https://www.zhihu.com/creator"
            post_id = f"zhihu_{int(time.time())}"

            try:
                # 方案1：优先从刚才网络拦截的 API 响应中提取
                if captured_pin_ids:
                    # 取最新一个捕获的想法 ID
                    post_id = captured_pin_ids[-1][1]
                    publish_url = f"https://www.zhihu.com/pin/{post_id}"
                    print(f"从网络响应拦截成功获取到想法 ID: {post_id}")
                else:
                    # 方案2：如果没拦截到，跳转到个人空间动态页，抓取最新的 opus 链接
                    # 我们可以通过获取当前页面中的链接或者从个人动态页提取作为兜底
                    print("未能直接拦截到想法 ID，正在尝试从个人动态页提取...")
                    await page.goto("https://www.zhihu.com/people/edit", wait_until="domcontentloaded")
                    await asyncio.sleep(5)
                    # 匹配主页的 /pin/ 链接
                    links = await page.locator("a").all()
                    for link in links:
                        href = await link.get_attribute("href") or ""
                        match = re.search(r'pin/(\d+)', href)
                        if match:
                            post_id = match.group(1)
                            publish_url = f"https://www.zhihu.com/pin/{post_id}"
                            print(f"从个人主页超链接中提取到想法 ID: {post_id}")
                            break

                print(json.dumps({
                    "status": "running",
                    "percent": 98,
                    "message": f"成功获取发布链接: {publish_url}"
                }))
                sys.stdout.flush()
            except Exception as e_url:
                print(json.dumps({
                    "status": "running",
                    "percent": 97,
                    "message": f"无法精确捕获作品链接，使用后台链接兜底: {str(e_url)}"
                }))
                sys.stdout.flush()

        except Exception as e_inner:
            # 异常时进行调试截图
            screenshot_path = "/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/zhihu_debug_screenshot.png"
            try:
                await page.screenshot(path=screenshot_path)
                print(json.dumps({
                    "status": "running",
                    "percent": 99,
                    "message": "已保存运行错误截图至 zhihu_debug_screenshot.png"
                }))
                sys.stdout.flush()
            except Exception:
                pass
            raise e_inner

        # 成功输出
        print(json.dumps({
            "status": "success",
            "percent": 100,
            "message": "知乎想法发布成功！",
            "publish_url": publish_url,
            "post_id": post_id
        }))
        sys.stdout.flush()

        await browser.close()


try:
    asyncio.run(publish())
except Exception as e:
    print(json.dumps({
        "status": "failed",
        "percent": 100,
        "message": f"知乎自动发布运行失败: {str(e)}"
    }))
    sys.stdout.flush()
    sys.exit(1)
