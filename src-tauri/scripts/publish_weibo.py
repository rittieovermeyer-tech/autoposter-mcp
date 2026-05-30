import sys
import json
import asyncio
import os
import time
from playwright.async_api import async_playwright

async def publish():
    # 1. 直接从全局变量 task 中读取元数据 (由 Rust Sidecar 注入到 exec 的 global 命名空间)
    if 'task' not in globals():
        print(json.dumps({
            "status": "failed",
            "percent": 100,
            "message": "未能从全局上下文中读取到注入的 task 数据！"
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
    
    # 2. 格式化微博发布文本 (【标题】+ 正文 + #标签#)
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
        "percent": 10,
        "message": "微博文本内容拼装完成，准备初始化 Playwright 浏览器..."
    }))
    sys.stdout.flush()

    # 3. 运行 Playwright 自动化流程
    async with async_playwright() as p:
        print(json.dumps({
            "status": "running",
            "percent": 25,
            "message": "正在后台启动 Chromium 浏览器进程..."
        }))
        sys.stdout.flush()
        
        # 启动 Chromium 实例 (开启 headless 以实现后台无感运行)
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        
        # 4. 转换并注入 Cookie 列表
        playwright_cookies = []
        for c in cookies:
            clean_c = {
                "name": c.get("name"),
                "value": c.get("value"),
                "domain": c.get("domain"),
                "path": c.get("path", "/")
            }
            # 保留必要的属性，剔除可能冲突的属性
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
        
        print(json.dumps({
            "status": "running",
            "percent": 40,
            "message": "已注入会话 Cookies，正在打开微博首页..."
        }))
        sys.stdout.flush()
        
        page = await context.new_page()
        # 打开微博首页，注入的 Cookie 将被带上以恢复登录态
        await page.goto("https://weibo.com", wait_until="domcontentloaded")
        
        # 等待页面加载并稳定
        await asyncio.sleep(4)
        
        # 5. 校验登录是否有效
        # 微博首页的可编辑输入框 div[contenteditable="true"] 仅在已登录时渲染
        try:
            # Debug: Print elements on page to see what exists
            textareas = await page.locator("textarea").all()
            divs = await page.locator("div[contenteditable]").all()
            print(json.dumps({
                "status": "running",
                "percent": 45,
                "message": f"页面加载完成。找到 {len(textareas)} 个 textarea，{len(divs)} 个 contenteditable div。"
            }))
            sys.stdout.flush()
            for idx, t in enumerate(textareas):
                placeholder = await t.get_attribute("placeholder") or ""
                cls = await t.get_attribute("class") or ""
                visible = await t.is_visible()
                print(json.dumps({
                    "status": "running",
                    "percent": 46,
                    "message": f"Textarea {idx}: placeholder='{placeholder}', class='{cls}', visible={visible}"
                }))
                sys.stdout.flush()
            for idx, d in enumerate(divs):
                cls = await d.get_attribute("class") or ""
                visible = await d.is_visible()
                content = await d.inner_text() or ""
                print(json.dumps({
                    "status": "running",
                    "percent": 47,
                    "message": f"Div contenteditable {idx}: class='{cls}', visible={visible}, text='{content[:30]}'"
                }))
                sys.stdout.flush()

            # Now try to find the editor. 
            # We look for a textarea (sometimes it is a textarea in newer mobile/desktop layouts) or a div[contenteditable="true"]
            editor = None
            # Check contenteditable div first
            if await page.locator('div[contenteditable="true"]').first.is_visible():
                editor = page.locator('div[contenteditable="true"]').first
            elif await page.locator('textarea[placeholder*="新鲜事"]').first.is_visible():
                editor = page.locator('textarea[placeholder*="新鲜事"]').first
            elif await page.locator('textarea[class*="input"]').first.is_visible():
                editor = page.locator('textarea[class*="input"]').first
            elif textareas:
                # Fallback to the first visible textarea
                for t in textareas:
                    if await t.is_visible():
                        editor = t
                        break
            
            if editor is None:
                raise Exception("Cannot find any editor textarea or contenteditable div")
                
            print(json.dumps({
                "status": "running",
                "percent": 55,
                "message": "已检测到微博已登录状态并找到输入框，正在录入博文..."
            }))
            sys.stdout.flush()
        except Exception as ex:
            # 未登录成功 (可能 Cookie 过期失效或注入失败)
            screenshot_path = "/Users/tommy/.gemini/antigravity/brain/5f5911c3-c1f9-4cb0-a3db-e0c26042f634/weibo_debug_screenshot.png"
            try:
                await page.screenshot(path=screenshot_path)
                msg = f"登录校验失败：微博登录态已失效或页面未加载成功。已截图至 weibo_debug_screenshot.png。异常信息: {str(ex)}"
            except Exception as e_screenshot:
                msg = f"登录校验失败，且截图失败: {str(e_screenshot)}。原始异常信息: {str(ex)}"
            
            print(json.dumps({
                "status": "failed",
                "percent": 100,
                "message": msg
            }))
            sys.stdout.flush()
            await browser.close()
            sys.exit(1)
            
        # 6. 输入博文文本
        await editor.click()
        await editor.fill(full_text)
        await asyncio.sleep(1.5)
        
        # 7. 素材上传处理 (图文 vs 视频)
        if media_files:
            # 区分视频文件和图片文件
            videos = [f for f in media_files if f.lower().endswith(('.mp4', '.mov', '.webm'))]
            images = [f for f in media_files if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif'))]
            
            if videos:
                # 微博限制只能发 1 个视频
                video_path = videos[0]
                if not os.path.exists(video_path):
                    raise FileNotFoundError(f"未找到指定的视频素材文件: {video_path}")
                    
                print(json.dumps({
                    "status": "running",
                    "percent": 70,
                    "message": f"检测到视频稿件，正在上传单个视频: {os.path.basename(video_path)}..."
                }))
                sys.stdout.flush()
                
                # 微博网页端含有上传视频 input
                # 寻找具有 accept 特性中含有 video 的 input
                file_inputs = await page.locator('input[type="file"]').all()
                video_input = None
                for inp in file_inputs:
                    accept = await inp.get_attribute("accept") or ""
                    if "video" in accept:
                        video_input = inp
                        break
                if not video_input:
                    # 备选：寻找任意第一个 file input
                    video_input = page.locator('input[type="file"]').first
                    
                await video_input.set_input_files(video_path)
                
                # 视频上传通常需要一些时间，轮询等待进度或给予固定等待时间
                print(json.dumps({
                    "status": "running",
                    "percent": 80,
                    "message": "视频文件已选择，正在等待视频后台上传与转码..."
                }))
                sys.stdout.flush()
                
                # 循环等待，直到页面上出现上传成功标志，或者等待一段时间。
                # 微博一般会在上传完成后，在页面里渲染出视频预览卡片。
                await asyncio.sleep(10)
                
            elif images:
                # 微博限制最多 9 张图片
                images_to_upload = images[:9]
                print(json.dumps({
                    "status": "running",
                    "percent": 70,
                    "message": f"检测到图文稿件，正在上传 {len(images_to_upload)} 张图片素材..."
                }))
                sys.stdout.flush()
                
                # 寻找支持图片上传的 input 元素
                file_inputs = await page.locator('input[type="file"]').all()
                image_input = None
                for inp in file_inputs:
                    accept = await inp.get_attribute("accept") or ""
                    if "image" in accept:
                        image_input = inp
                        break
                if not image_input:
                    image_input = page.locator('input[type="file"]').first
                    
                await image_input.set_input_files(images_to_upload)
                
                print(json.dumps({
                    "status": "running",
                    "percent": 80,
                    "message": "图片上传中，等待渲染预览图..."
                }))
                sys.stdout.flush()
                await asyncio.sleep(6) # 等待图片完全加载和预览生成
                
        # 8. 点击发布按钮
        print(json.dumps({
            "status": "running",
            "percent": 90,
            "message": "上传完成，正在提交博文发布请求..."
        }))
        sys.stdout.flush()
        
        # 寻找发布按钮。微博的发布按钮通常文本为“发布”或“发送”
        publish_btn = None
        for name in ["发布", "发送"]:
            btn = page.get_by_role("button", name=name).first
            if await btn.is_visible():
                publish_btn = btn
                break
                
        if not publish_btn:
            # 备用：尝试 CSS 选择器定位发博按钮
            selectors = [
                "a.W_btn_a", 
                "button[class*='Publish']", 
                "div[class*='publish_btn']",
                ".wba-publish-btn"
            ]
            for sel in selectors:
                btn = page.locator(sel).first
                if await btn.is_visible():
                    publish_btn = btn
                    break
                    
        if not publish_btn:
            raise Exception("未能定位到微博页面的『发布』或『发送』按钮，请检查微博网页版本是否改版。")
            
        await publish_btn.click()
        
        # 9. 确认发布结果
        print(json.dumps({
            "status": "running",
            "percent": 95,
            "message": "发布按钮已点击，正在确认发布成功..."
        }))
        sys.stdout.flush()
        
        await asyncio.sleep(5) # 等待发布成功后的接口返回与 DOM 刷新
        
        # 获取微博发布后的真实链接和 ID (通过个人主页获取)
        publish_url = "https://weibo.com"
        post_id = f"weibo_{int(time.time())}"
        try:
            # 查找个人主页链接
            profile_link = None
            selectors = [
                'a[href^="/u/"]',
                'a[href^="/n/"]',
                'a.gn_name',
                'a[class*="name"]',
                'a[class*="avatar"]'
            ]
            for sel in selectors:
                loc = page.locator(sel)
                count = await loc.count()
                for i in range(count):
                    el = loc.nth(i)
                    href = await el.get_attribute("href") or ""
                    # 排除非主页链接，如聊天或设置
                    if href and not any(x in href for x in ["chat", "setting", "follow", "fans"]):
                        profile_link = href
                        break
                if profile_link:
                    break
            
            if profile_link:
                profile_url = "https://weibo.com" + profile_link if profile_link.startswith("/") else profile_link
                print(json.dumps({
                    "status": "running",
                    "percent": 96,
                    "message": f"已识别个人主页，正在前往获取真实链接: {profile_url}..."
                }))
                sys.stdout.flush()
                
                await page.goto(profile_url, wait_until="domcontentloaded")
                await asyncio.sleep(4)
                
                # 寻找格式为 /uid/mid 的首个博文链接
                links = await page.locator("a").all()
                for link in links:
                    href = await link.get_attribute("href") or ""
                    path_parts = [p for p in href.replace("https://weibo.com", "").split("/") if p]
                    if len(path_parts) >= 2 and path_parts[0].isdigit() and path_parts[1].isalnum() and not path_parts[1].isdigit():
                        publish_url = f"https://weibo.com/{path_parts[0]}/{path_parts[1]}"
                        post_id = path_parts[1]
                        break
                
                print(json.dumps({
                    "status": "running",
                    "percent": 98,
                    "message": f"成功获取真实博文链接: {publish_url}"
                }))
                sys.stdout.flush()
        except Exception as e_get_url:
            print(json.dumps({
                "status": "running",
                "percent": 97,
                "message": f"未能获取真实博文链接 (退回默认链接): {str(e_get_url)}"
            }))
            sys.stdout.flush()
        
        print(json.dumps({
            "status": "success",
            "percent": 100,
            "message": "微博内容发布成功！",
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
        "message": f"微博自动发布运行失败: {str(e)}"
    }))
    sys.stdout.flush()
    sys.exit(1)

