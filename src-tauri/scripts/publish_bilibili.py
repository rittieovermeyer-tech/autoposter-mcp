import sys
import json
import asyncio
import os
import time
from playwright.async_api import async_playwright

async def check_risk_verification(page, step_name):
    """检测并等待B站安全风控/验证码/短信验证弹窗完成（支持全 Frame 扫描）"""
    risk_selectors = [
        ".base-verify",
        ".risk-captcha",
        ".sms-verify",
        ".geetest_holder",
        ".sec-code-container",
        ".bili-captcha",
        "iframe[src*='geetest']",
        ".bili-dialog-box",
        ".bili-dialog",
        ".verify-wrap"
    ]
    risk_texts = ["请完成短信验证", "安全验证", "验证码发送", "验证码已发送", "滑动验证", "拖动滑块"]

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
            "message": f"【风控拦截】检测到B站触发安全验证/短信验证码（触发源: {triggered_by}）。已拉起浏览器，请在弹出的窗口中手动完成验证（如拖动滑块或输入短信验证码），系统将自动继续发布..."
        }))
        sys.stdout.flush()

        # 循环等待验证通过（即所有 Frame 中的风控元素完全消失）
        max_wait_seconds = 180  # 最多等待 3 分钟
        for i in range(int(max_wait_seconds / 2)):
            await asyncio.sleep(2)
            
            still_risk = False
            # 重新获取最新的 frames 列表以应对动态加载的 iframe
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

async def publish():
    # 1. 直接从全局变量 task 中读取元数据 (由 Rust Sidecar 注入到 exec 的 global 命名空间)
    if 'task' not in globals():
        print(json.dumps({
            "status": "failed",
            "percent": 100,
            "message": "未能从全局上下文中读取到注入 of task 数据！"
        }))
        sys.stdout.flush()
        sys.exit(1)
        
    meta = globals()['task']
    
    # 提取发布参数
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
        
    # 判断是视频投稿流还是动态图文投稿流
    videos = [f for f in media_files if f.lower().endswith(('.mp4', '.mov', '.webm', '.avi', '.flv', '.mkv'))]
    is_video_flow = len(videos) > 0
    
    print(json.dumps({
        "status": "running",
        "percent": 10,
        "message": f"内容解析完成：{'视频投稿流' if is_video_flow else '动态图文投稿流'}。正在初始化 Playwright 浏览器..."
    }))
    sys.stdout.flush()
    
    async with async_playwright() as p:
        print(json.dumps({
            "status": "running",
            "percent": 25,
            "message": "正在启动 Chromium 浏览器..."
        }))
        sys.stdout.flush()
        
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        
        # 转换并注入 Cookie 列表
        playwright_cookies = []
        dede_user_id = None
        for c in cookies:
            clean_c = {
                "name": c.get("name"),
                "value": c.get("value"),
                "domain": c.get("domain"),
                "path": c.get("path", "/")
            }
            if c.get("name") == "DedeUserID":
                dede_user_id = c.get("value")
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
        
        try:
            if is_video_flow:
                # ======================== 视频投稿流程 ========================
                target_url = "https://member.bilibili.com/platform/upload/video/frame"
                print(json.dumps({
                    "status": "running",
                    "percent": 40,
                    "message": f"已注入 Cookies，正在打开 B站视频投稿页面: {target_url}..."
                }))
                sys.stdout.flush()
                
                await page.goto(target_url, wait_until="domcontentloaded")
                await asyncio.sleep(4)
                await check_risk_verification(page, "打开投稿页面")
                
                # 校验登录状态
                if "login" in page.url or "passport" in page.url:
                    raise Exception("登录校验失败：Bilibili 登录态已失效。")
                    
                print(json.dumps({
                    "status": "running",
                    "percent": 50,
                    "message": "已成功登录创作者中心，正在准备上传视频文件..."
                }))
                sys.stdout.flush()
                
                # 定位上传 file input (有些是隐藏的，必须等待 attached 状态而不仅是 visible)
                await page.wait_for_selector('input[type="file"]', state="attached", timeout=15000)
                file_input = page.locator('input[type="file"]').first
                video_path = videos[0]
                if not os.path.exists(video_path):
                    raise FileNotFoundError(f"找不到本地视频文件: {video_path}")
                await file_input.set_input_files(video_path)
                await asyncio.sleep(5)  # 留出足够的时间让风控/验证弹窗渲染和动画完成
                await check_risk_verification(page, "上传视频")
                    
                print(json.dumps({
                    "status": "running",
                    "percent": 60,
                    "message": "视频已开始上传，正在填写表单信息（标题、分区、简介、标签）..."
                }))
                sys.stdout.flush()
                
                # 等待表单渲染（通过等待标题输入框出现）
                title_selector = 'input[placeholder*="标题"], input[class*="title"], input[maxlength="80"]'
                try:
                    await page.wait_for_selector(title_selector, timeout=20000)
                except Exception:
                    # 备用等待：有些可能在 iframe 中或有不同的渲染
                    await asyncio.sleep(5)
                
                await check_risk_verification(page, "准备填写表单")
                
                # 1. 录入标题
                title_el = None
                title_candidates = [
                    'input[placeholder*="标题"]',
                    'input[placeholder*="请输入稿件"]',
                    'input[class*="title"]',
                    'input[maxlength="80"]'
                ]
                for sel in title_candidates:
                    loc = page.locator(sel).first
                    if await loc.is_visible():
                        title_el = loc
                        break
                
                if title_el:
                    await title_el.click()
                    await title_el.fill(title[:80]) # 限制 80 字
                    await asyncio.sleep(1)
                else:
                    print(json.dumps({
                        "status": "running",
                        "percent": 65,
                        "message": "警告：未能明确定位标题栏，尝试使用默认标题"
                    }))
                    sys.stdout.flush()
                    
                # 2. 录入制作类型（默认“自制”）
                try:
                    declar_btn = page.locator('span:has-text("自制"), label:has-text("自制"), [class*="declaration"] span').first
                    if await declar_btn.is_visible():
                        await declar_btn.click()
                        await asyncio.sleep(0.5)
                except Exception:
                    pass
                    
                # 3. 选择分区（默认 生活-综合 分区）
                try:
                    channel_selector = page.locator('.channel-select, .pre-channel-select, [class*="channel-select"]').first
                    if await channel_selector.is_visible():
                        await channel_selector.click()
                        await asyncio.sleep(1)
                        # 点击“生活”
                        await page.get_by_text("生活").first.click()
                        await asyncio.sleep(0.5)
                        # 点击“综合”
                        await page.get_by_text("综合").first.click()
                        await asyncio.sleep(0.5)
                except Exception as e_channel:
                    print(json.dumps({
                        "status": "running",
                        "percent": 68,
                        "message": f"警告：分区选择自动操作异常（将采用B站推荐分区）: {str(e_channel)}"
                    }))
                    sys.stdout.flush()
                    
                # 4. 录入简介 (Description)
                desc_el = None
                desc_candidates = [
                    'textarea[placeholder*="详细的简介"]',
                    'textarea[placeholder*="填写更丰富"]',
                    '[class*="desc"] textarea',
                    'textarea[maxlength="2000"]',
                    'div[contenteditable="true"][placeholder*="简介"]'
                ]
                for sel in desc_candidates:
                    loc = page.locator(sel).first
                    if await loc.is_visible():
                        desc_el = loc
                        break
                
                if desc_el:
                    await desc_el.click()
                    await desc_el.fill(content[:2000]) # 限制 2000 字
                    await asyncio.sleep(1)
                    
                # 5. 录入标签 (Tags)
                tag_input = None
                tag_candidates = [
                    'input[placeholder*="按回车键"]',
                    'input[placeholder*="添加标签"]',
                    '.tag-input',
                    '.input-tag',
                    'input[placeholder*="标签"]'
                ]
                for sel in tag_candidates:
                    loc = page.locator(sel).first
                    if await loc.is_visible():
                        tag_input = loc
                        break
                
                if tag_input and tags:
                    for t in tags[:12]: # B站限制最多 12 个标签
                        await tag_input.click()
                        await tag_input.fill(t.strip())
                        await asyncio.sleep(0.5)
                        await tag_input.press("Enter")
                        await asyncio.sleep(0.5)
                
                await check_risk_verification(page, "填写表单")
                
                # 6. 等待上传进度 100%
                print(json.dumps({
                    "status": "running",
                    "percent": 80,
                    "message": "表单录入完毕，正在等待视频在后台完全上传完毕..."
                }))
                sys.stdout.flush()
                
                upload_success = False
                for _ in range(30): # 最大等待 5 分钟 (30 * 10s)
                    await check_risk_verification(page, "视频上传等待")
                    page_content = await page.content()
                    if "上传成功" in page_content or "成功" in page_content:
                        upload_success = True
                        break
                    await asyncio.sleep(10)
                    
                if not upload_success:
                    print(json.dumps({
                        "status": "running",
                        "percent": 85,
                        "message": "未检测到明确的成功上传文字，尝试直接点击提交按钮..."
                    }))
                    sys.stdout.flush()
                    
                # 7. 点击提交/发布按钮
                submit_btn = None
                for name in ["立即投稿", "发布", "保存"]:
                    btn = page.get_by_role("button", name=name).first
                    if await btn.is_visible():
                        submit_btn = btn
                        break
                
                if not submit_btn:
                    submit_btn = page.locator('.submit-btn, [class*="submit-btn"], button[class*="submit"]').first
                    
                if submit_btn:
                    await submit_btn.click()
                    print(json.dumps({
                        "status": "running",
                        "percent": 95,
                        "message": "点击投稿按钮，等待提交反馈..."
                    }))
                    sys.stdout.flush()
                    await asyncio.sleep(6) # 等待页面响应
                else:
                    raise Exception("无法定位到视频发布『立即投稿』按钮")
                    
                # 8. 获取发布成功的 BV号/视频链接
                publish_url = "https://member.bilibili.com/platform/upload-manager/depot"
                post_id = f"bili_video_{int(time.time())}"
                try:
                    page_text = await page.inner_text("body")
                    import re
                    bv_match = re.search(r'(BV[A-Za-z0-9]{10})', page_text)
                    if bv_match:
                        bv_id = bv_match.group(1)
                        publish_url = f"https://www.bilibili.com/video/{bv_id}"
                        post_id = bv_id
                except Exception:
                    pass
                    
            else:
                # ======================== 动态投稿流程 ========================
                target_url = "https://t.bilibili.com"
                print(json.dumps({
                    "status": "running",
                    "percent": 40,
                    "message": f"已注入 Cookies，正在打开 B站动态主页: {target_url}..."
                }))
                sys.stdout.flush()
                
                await page.goto(target_url, wait_until="domcontentloaded")
                await asyncio.sleep(4)
                await check_risk_verification(page, "打开动态主页")
                
                # 校验登录状态 (检查是否跳转回 passport)
                if "login" in page.url or "passport" in page.url:
                    raise Exception("登录校验失败：Bilibili 登录态已失效。")
                    
                # 格式化动态文本内容
                full_text = ""
                if title.strip():
                    full_text += f"【{title.strip()}】\n"
                full_text += content
                if tags:
                    tag_text = " ".join([f"#{t.strip()}#" for t in tags if t.strip()])
                    if tag_text:
                        full_text += f"\n{tag_text}"
                        
                print(json.dumps({
                    "status": "running",
                    "percent": 50,
                    "message": "成功登录 B站动态页。正在寻找输入编辑框..."
                }))
                sys.stdout.flush()
                
                # 定位动态编辑器
                editor = None
                editor_candidates = [
                    'div[contenteditable="true"]',
                    'textarea[placeholder*="分享"]',
                    '.textarea-wrap textarea',
                    'div[placeholder*="有什么想和大家分享"]'
                ]
                for sel in editor_candidates:
                    loc = page.locator(sel).first
                    if await loc.is_visible():
                        editor = loc
                        break
                
                if not editor:
                    # 备选方案：尝试点击唤起输入框
                    launcher = page.locator('[class*="publish"], [class*="textarea"]').first
                    if await launcher.is_visible():
                        await launcher.click()
                        await asyncio.sleep(1)
                        editor = page.locator('div[contenteditable="true"]').first
                        
                if not editor:
                    raise Exception("无法定位到 B站动态输入框")
                    
                await editor.click()
                await editor.fill(full_text)
                await asyncio.sleep(1.5)
                await check_risk_verification(page, "填写动态正文")
                
                # 上传图片素材
                images = [f for f in media_files if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif'))]
                if images:
                    print(json.dumps({
                        "status": "running",
                        "percent": 70,
                        "message": f"检测到图文稿件，正在上传 {len(images[:9])} 张图片..."
                    }))
                    sys.stdout.flush()
                    
                    # 确保上传区域展示出来 (点击工具栏的图片按钮)
                    if not await page.locator('.bili-pics-uploader__add').first.is_visible():
                        image_btn = page.locator('.bili-dyn-publishing__tools__item.pic').first
                        if await image_btn.is_visible():
                            await image_btn.click()
                            await asyncio.sleep(1.5)
                        
                    # 定位图片并上传，优先使用 file chooser
                    try:
                        async with page.expect_file_chooser() as fc_info:
                            await page.locator('.bili-pics-uploader__add').first.click()
                        file_chooser = await fc_info.value
                        await file_chooser.set_files(images[:9])
                    except Exception as e_upload:
                        # 降级方案：如果点击 add 触发 file chooser 失败，尝试直接找 input 注入
                        file_input = page.locator('input[type="file"]').first
                        await file_input.set_input_files(images[:9])
                    
                    print(json.dumps({
                        "status": "running",
                        "percent": 80,
                        "message": "图片上传中，等待渲染预览缩略图..."
                    }))
                    sys.stdout.flush()
                    await asyncio.sleep(6) # 等待图片上传完毕
                    await check_risk_verification(page, "上传图片")
                    
                # 点击发布按钮
                print(json.dumps({
                    "status": "running",
                    "percent": 90,
                    "message": "编辑完成，正在点击发布动态..."
                }))
                sys.stdout.flush()
                
                publish_btn = None
                btn_selectors = [
                    '.bili-dyn-publishing__btn',
                    '[class*="publishing__btn"]',
                    '.bili-rich-textarea__btn',
                    '.bili-dyn-publishing__control button',
                    'text="发布"',
                    'text="发送"',
                    '.publish-btn',
                    '[class*="publish"]'
                ]
                for sel in btn_selectors:
                    loc = page.locator(sel).first
                    if await loc.is_visible():
                        publish_btn = loc
                        break
                        
                await check_risk_verification(page, "发布前校验")
                        
                if publish_btn:
                    await publish_btn.click()
                    await asyncio.sleep(1)
                    
                    # 检测是否弹出动态使用规范协议弹窗
                    try:
                        agreement_btn = page.get_by_text("确认并发送").first
                        await agreement_btn.wait_for(state="visible", timeout=4000)
                    except Exception:
                        agreement_btn = None

                    if agreement_btn:
                        print(json.dumps({
                            "status": "running",
                            "percent": 93,
                            "message": "检测到『动态使用规范』协议弹窗，正在自动点击确认并发送..."
                        }))
                        sys.stdout.flush()
                        await agreement_btn.click()
                        await asyncio.sleep(3)

                    await asyncio.sleep(2.5)
                else:
                    raise Exception("无法定位到动态『发布』按钮")
                    
            # 获取发布的真实动态链接 (通过读取 cookie 里的 DedeUserID 访问个人空间动态)
            publish_url = "https://t.bilibili.com"
            post_id = f"bili_dyn_{int(time.time())}"
            if dede_user_id:
                try:
                    space_url = f"https://space.bilibili.com/{dede_user_id}/dynamic"
                    print(json.dumps({
                        "status": "running",
                        "percent": 96,
                        "message": f"已识别 UID，前往个人动态空间抓取链接: {space_url}..."
                    }))
                    sys.stdout.flush()

                    captured_dyn_id = None
                    async def handle_response(response):
                        nonlocal captured_dyn_id
                        if "polymer/web-dynamic/v1/feed/space" in response.url:
                            try:
                                res_json = await response.json()
                                items = res_json.get("data", {}).get("items", [])
                                for item in items:
                                    item_str = json.dumps(item, ensure_ascii=False)
                                    if content.strip() in item_str or (title.strip() and title.strip() in item_str):
                                        captured_dyn_id = item.get("id_str")
                                        if captured_dyn_id:
                                            break
                            except Exception:
                                pass

                    page.on("response", handle_response)
                    
                    await page.goto(space_url, wait_until="domcontentloaded")
                    try:
                        await page.wait_for_load_state("networkidle", timeout=5000)
                    except Exception:
                        pass
                    await page.evaluate("window.scrollBy(0, 300)")
                    await asyncio.sleep(4)
                    
                    if captured_dyn_id:
                        publish_url = f"https://www.bilibili.com/opus/{captured_dyn_id}"
                        post_id = captured_dyn_id
                    else:
                        links = await page.locator("a").all()
                        for link in links:
                            href = await link.get_attribute("href") or ""
                            import re
                            match = re.search(r'(?:t\.bilibili\.com/|bilibili\.com/opus/|/opus/)(\d+)', href)
                            if match:
                                dyn_id = match.group(1)
                                publish_url = f"https://www.bilibili.com/opus/{dyn_id}"
                                post_id = dyn_id
                                break
                    
                    print(json.dumps({
                        "status": "running",
                        "percent": 98,
                        "message": f"成功抓取动态链接: {publish_url}"
                    }))
                    sys.stdout.flush()
                except Exception as e_get_dyn:
                    print(json.dumps({
                        "status": "running",
                        "percent": 97,
                        "message": f"未能抓取到具体动态链接，退回默认地址: {str(e_get_dyn)}"
                    }))
                    sys.stdout.flush()
                    
        except Exception as e_inner:
            screenshot_path = "/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/bilibili_debug_screenshot.png"
            try:
                await page.screenshot(path=screenshot_path)
                print(json.dumps({
                    "status": "running",
                    "percent": 99,
                    "message": "已成功保存运行错误截图至 bilibili_debug_screenshot.png"
                }))
                sys.stdout.flush()
            except Exception:
                pass
            
            # Check for general login issues to report cleaner message
            login_indicators = ['text="登录"', '.login-btn', '.nav-login', '[class*="login"]']
            is_logged_out = False
            for indicator in login_indicators:
                try:
                    if await page.locator(indicator).first.is_visible():
                        is_logged_out = True
                        break
                except Exception:
                    pass
                    
            if is_logged_out or "login" in page.url or "passport" in page.url:
                raise Exception("登录校验失败：Bilibili 登录态已失效或未登录。已截图至 bilibili_debug_screenshot.png")
            else:
                raise e_inner
                
        # 成功输出
        print(json.dumps({
            "status": "success",
            "percent": 100,
            "message": "Bilibili 内容发布成功！",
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
        "message": f"Bilibili 自动发布运行失败: {str(e)}"
    }))
    sys.stdout.flush()
    sys.exit(1)
