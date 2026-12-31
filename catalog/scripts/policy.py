"""Reviewed input selection and first-match routing fixtures. No device policy here."""
import re

# Each pair lists keys in curated.json, then keys in upstream.json.
# Process the most specific services first. Order also drives REPORT.md.
GROUPS = {
    "Claude-DNS": ("Claude-DNS", ""),
    "Claude-Network": ("Claude-Network", ""),
    "AI-Domain": ("AI-Domain", ""),
    "AI-Network": ("AI-Network", ""),
    "AI-Voice": ("", "voice"),
    "Academic": ("CARSI ScholarCore", "category-scholar-!cn google-scholar"),
    "GitHub": ("", "github npmjs"),
    "iCloud": ("AppleAccount", "icloud"),
    "YouTube": ("", "youtube"),
    "TikTok": ("", "tiktok"),
    "Telegram": ("Telegram", ""),
    "Telegram-IP": ("", "telegram"),
    "Discord": ("Discord", ""),
    "Spotify": ("", "spotify"),
    "Bilibili-Intl": ("", "biliintl"),
    "Bilibili": ("", "bilibili"),
    "PrimeVideo": ("", "primevideo"),
    "Amazon": ("Amazon AmazonCN", ""),
    "ByteDance-CN": ("ByteDanceCN", ""),
    "Apple-CN": ("", "apple-cn"),
    "Apple": ("", "apple"),
    "Google": ("", "google"),
    "Microsoft": ("Office Bing", "microsoft onedrive bing"),
    "Meta": ("Meta Facebook Instagram Threads WhatsApp", ""),
    "Media": ("", "netflix disney twitch"),
    "Cloudflare": ("Cloudflare", ""),
    "China-Direct": ("", "direct"),
}
RULES = {"Claude-Network", "AI-Network", "AI-Voice", "Telegram-IP"}

# High-noise families use positive product names, not every defensive domain,
# marketing site, cloud tenant, acquisition or related company's game.
ROOTS = {
    "apple": """
        aaplimg.com apple-appstore.cn apple-dns.cn apple-dns.com apple-dns.com.cn
        apple-mapkit.com apple-maps.cn apple-support.akadns.net apple.news
        apple.com.akadns.net apple.com.edgekey.net applemusic.com appleswift.com
        appletv.com beatsbydre.com cdn-apple.com cdn-apple.com.akadns.net
        itunes-apple.com.akadns.net mzstatic.com shazam.com siri.com swift.org
    """,
    "google": """
        1e100.net android.com androidify.com apigee.com bazel.build blogger.com
        blogblog.com chrome.com chromebook.com chromecast.com chromeos.dev
        chromestatus.com chromium.org dart.dev dartlang.org dartpad.dev deps.dev
        docs.new fastlane.tools firebase.com firebase.dev fitbit.com flutter.dev
        fuchsia.dev g.cn g.co g.dev g.page gcr.io gmail.com gmodules.com
        go.dev godoc.org golang.org goo.gl googleapis.cn googleapis.com
        googleapps.com googleblog.com googlebot.com googlecert.net googlecode.com
        googledomains.com googledrive.com googleearth.com googlegroups.com
        googlemail.com googlemaps.com googlephotos.com googleplay.com
        googlesource.com googlestore.com googleusercontent.com googlezip.net
        gstatic.cn gstatic.com gsuite.com gvt0.com gvt1.com gvt1-cn.com
        gvt2.com gvt2-cn.com gvt3.com gvt5.com gvt6.com gvt7.com gvt9.com
        kaggle.com kaggle.io kaggle.net kaggleusercontent.com material.io meet.new
        nest.com pub.dev recaptcha.net recaptcha-cn.net sheets.new slides.new
        tenor.com tensorflow.org tfhub.dev v8.dev waze.com web.dev webrtc.org
        widevine.com withgoogle.com googleapis-cn.com googleapps-cn.com
        gstatic-cn.com c.pki.goog crl.pki.goog crls.pki.goog i.pki.goog
        o.pki.goog ocsp.pki.goog google-ohttp-relay-safebrowsing.fastly-edge.com
    """,
    "microsoft": """
        aadrm.com aka.ms appcenter.ms asp.net aspnetcdn.com azure.cn
        azure-dns.com azure-dns.net azure-dns.org
        azure-dns.info azurecomcdn.net blazor.net docs.com dot.net dynamics.com
        dynamics.cn exp-tas.com gfx.ms hotmail.com hotmail.net live.com live.net
        microsoft365.com microsoftazuread-sso.com microsoftcloud.com
        microsoftedge.com microsoftedgeinsider.com microsoftonline.com
        microsoftonline-p.com microsoftonline.cn microsoftonline-p.cn
        msauth.net msauth.cn msdn.com msedge.net msftauth.net msftauthimages.net
        msftauth.cn msftconnecttest.com msftncsi.com msftstatic.com msidentity.com
        msn.cn msn.net msn.com msocdn.com msocsp.com msft.net nuget.org
        office365.cn office365.com office.net office.com officewebapps.cn
        onenote.com onenote.net onestore.ms outlook.com outlook.cn
        passport.net powerbi.com powerautomate.com powershellgallery.com
        sfx.ms sharepoint.cn sharepoint.com sharepointonline.com skype.com
        skype.net skypeassets.com skypeassets.net surface.com svc.ms sway.com
        sysinternals.com virtualearth.net visualstudio.com visualstudio.net
        vsassets.io vscode-cdn.net vscode-unpkg.net vscode-webview.net
        vscode.dev windows.com windowsazure.com windowsupdate.com yammer.com
    """,
    "bing": "bing.com bing.com.cn bing.net bingapis.com bingstatic.com bingvisualsearch.com",
    "icloud": """
        icloud.com icloud.com.cn icloud-content.com icloud-content.com.cn
        icloud.com.akadns.net icloud.com.edgekey.net icloud-sandbox.com
        icloud.net.cn me.com
    """,
    "netflix": """
        netflix.com netflix.ca netflix.net netflix.com.edgesuite.net nflxext.com
        nflximg.com nflximg.net nflxsearch.net nflxso.net nflxvideo.net
    """,
    "disney": """
        bamgrid.com bamtech.net dilcdn.com disney-plus.net disneyplus.com
        disneystreaming.com dssott.com espn.com espn.net espncdn.com
        hotstar.com hotstar-cdn.net hotstarext.com hulu.com hulu.jp hulu.tv
        hulu.us huluim.com huluplus.com hulustream.com hulutv.com
        starott.com starplus.com streamingdisney.net
    """,
    "twitch": """
        ext-twitch.tv jtvnw.net live-video.net ttvnw.net twitch.tv twitchcdn.net twitchsvc.net
    """,
    "spotify": """
        byspotify.com pscdn.co scdn.co spoti.fi spotify.com spotify.link
        spotifycdn.com spotifycdn.net spotifycodes.com tospotify.com
    """,
}
ROOTS = {k: frozenset(v.split()) for k, v in ROOTS.items()}

# Membership checks are anchored to reviewed inputs. These patterns never
# become routing rules. Never infer new domains by concatenating country codes.
REGIONAL = re.compile(r"(?:apple|applestore|itunes|google|microsoft)\.(?:(?:com?|net)\.)?[a-z]{2,3}")
OMIT = {
    "apple-cn": r"^(?:iadsdk|cstat|xp|experiments|mensura|shazam-insights)\.",
    "github": r"copilot|collector\.|^github\.ai$|githubhackathon|thegithubshop",
    "tiktok": r"^(?:ads|analytics)[.-]|appsflyer|bytedapm|snssdk|amemv",
    "youtube": r"^ads\.|^withyoutube\.",
    "primevideo": r"^(?:images-|msh\.|static\.siege-)",
    "bilibili": r"game|^bigfun|^bili(?:comic|bilipay)|^missevan|^maoer",
    "biliintl": r"^apm-",
    "category-scholar-!cn": (
        r"^(?:b-ok\.|[a-z0-9]*1lib\.|book4you\.|bookfi\.|booksc\.|bookshome\.|"
        r"libsolutions\.|sci-hub\.|sci\.hubg\.|singlelogin\.|z-lib|zlib|mit\.net$)"
    ),
    "direct": (
        r"(^|[.-])(?:ad|ads|adx|advertising|analytics|telemetry|tracker|tracking|"
        r"click|admob|adservice|adserver|adtech|adview|appsflyer|marketing|adnet|"
        r"admonitor|adtrack|adpush|doubleclick|adroll|admaster|adblock|adguard)[.-]|"
        r"^(?:openai|tiktok|youtube-|google-hub|ibytedapm|apptrackerlink|imagineadtech|"
        r"mtadvert|trackingio|cloudfront-|cloudflare|local\.|local-ip\.|corp\.|tb-whatsapp)|"
        r"^(?:ad[0-9]|ads|adx|admob|adtrack|adserv|adview|adnet|advert|adtech|umeng|"
        r"pangolin|pglstatp|cloudflareinsights|cnzz|cdnchatgpt|chatgptboke)|"
        r"(?:[0-9]ads|adx|admob|analytics|appsflyer|doubleclick|marketing|"
        r"tracker|tracking|telemetry|[a-z]ads)\.(?:com|cn|net|mobi|org)$"
    ),
}
OMIT = {k: re.compile(v) for k, v in OMIT.items()}


def selected(key, domain):
    host = domain.removeprefix(".")
    # Keep the domestic core and common media / cloud zones. Other long-tail
    # zones can still use the downstream GEOIP,CN rule.
    if key == "direct" and host.rsplit(".", 1)[-1] not in {
            "cn", "com", "net", "org", "xn--fiqs8s", "fm", "tv", "cloud", "me"}:
        return False
    if key in ROOTS:
        if key in ("apple", "google", "microsoft") and REGIONAL.fullmatch(host):
            return True
        return host in ROOTS[key]
    return key not in OMIT or not OMIT[key].search(host)


# Each fixture is checked against the complete ordered catalog, including
# network supplements with exact hosts and limited wildcard patterns.
SAMPLES = {
    "Claude-DNS": """
        claude.ai api.anthropic.com console.anthropic.com bridge.claudeusercontent.com
        platform.claude.com code.claude.com x.livepreview.claude.app demo.claudemcpcontent.com
        claude.googleapis.com aws-external-anthropic.us-west-2.api.aws anthropic.auth0.com
        anthropic-com.ghost.io anthropic.com.cdn.cloudflare.net ant.dev anthropic.team
        chatbotclaude.com claudemcpclient.com servd-anthropic-website.b-cdn.net
    """,
    "Claude-Network": "challenges.cloudflare.com js.hcaptcha.com imgs.hcaptcha.com",
    "AI-Domain": """
        api.openai.com chatgpt.com ws.chatgpt.com codex.openai.com files.oaiusercontent.com
        sora.com gemini.google.com aistudio.google.com notebooklm.google.com
        generativelanguage.googleapis.com antigravity.google antigravity-pa.googleapis.com
        cloudcode-pa.googleapis.com aiplatform.googleapis.com api.individual.githubcopilot.com
        copilot-proxy.githubusercontent.com copilot.microsoft.com copilot.cloud.microsoft
        api2.cursor.sh cursor.com grok.com grok.x.com api.x.ai perplexity.ai
        meta.ai ai.meta.com huggingface.co mistral.ai cohere.com midjourney.com
        openrouter.ai groq.com poe.com elevenlabs.io suno.com jetbrains.ai windsurf.com
        apple-relay.apple.com apple-relay.cloudflare.com apple-relay.mask.apple-dns.net
        demo.openai.azure.com gateway.ai.cloudflare.com
    """,
    "AI-Network": """
        us-central1-aiplatform.googleapis.com us-east1-aiplatform.mtls.googleapis.com
        bedrock-runtime.us-west-2.amazonaws.com bedrock-mantle.us-east-1.amazonaws.com
        chatgpt-async-webps-prod-east-1.webpubsub.azure.com
    """,
    "Academic": """
        ds.carsi.edu.cn link.springer.com springernature.com ieeexplore.ieee.org
        arxiv.org doi.org sciencedirect.com www.elsevier.com scholar.google.com nature.com
    """,
    "GitHub": "github.com api.github.com raw.githubusercontent.com ghcr.io registry.npmjs.org",
    "iCloud": """
        account.apple.com appleid.apple.com appleid.cdn-apple.com idmsa.apple.com gsa.apple.com
        setup.icloud.com mask.icloud.com icloud.com.cn icloud-content.com api.apple-cloudkit.com
        xp.apple.com guzzoni.apple.com netcts.cdn-apple.com auth.gsa.apple.com
        sequoia.cdn-apple.com sandbox.itunes.apple.com
    """,
    "YouTube": "www.youtube.com music.youtube.com youtubei.googleapis.com r1.googlevideo.com i.ytimg.com",
    "TikTok": "www.tiktok.com api.tiktokv.com v.tiktokcdn.com",
    "Telegram": "t.me web.telegram.org telegram.me",
    "Discord": "discord.gg gateway.discord.gg discord.com cdn.discordapp.com discord.media",
    "Spotify": "open.spotify.com i.scdn.co spotifycdn.com",
    "Bilibili-Intl": "bilibili.tv api.global.bilibili.com app.global.bilibili.com biliintl.com",
    "Bilibili": "bilibili.com www.bilibili.com api.bilibili.com bilivideo.com hdslb.com b23.tv",
    "PrimeVideo": "www.primevideo.com amazonvideo.com aiv-cdn.net",
    "Amazon": "www.amazon.com amazon.co.jp amazon.cn www.amazon.cn media-amazon.com",
    "ByteDance-CN": "douyin.com www.douyin.com feishu.cn jianying.com snssdk.com amemv.com",
    "Apple-CN": "www.apple.com apps.apple.com updates.cdn-apple.com",
    "Apple": "apple.com developer.apple.com testflight.apple.com push.apple.com",
    "Google": "www.google.cn google.cn www.google.com play.google.com accounts.google.com maps.googleapis.com mail.google.com",
    "Microsoft": "www.microsoft.com login.microsoftonline.com office.com onedrive.live.com www.bing.com",
    "Meta": "facebook.com graph.instagram.com threads.net threads.com whatsapp.com messenger.com meta.com",
    "Media": "www.netflix.com nflxvideo.net disneyplus.com twitch.tv hulu.com",
    "Cloudflare": "cloudflare.com www.cloudflare.com dash.cloudflare.com api.cloudflare.com",
    "China-Direct": """
        baidu.com www.baidu.com qq.com www.qq.com weixin.qq.com taobao.com www.taobao.com
        jd.com alipay.com 163.com 126.com weibo.com zhihu.com aliyun.com mi.com 12306.cn www.12306.cn
    """,
    None: """
        x.com app.notion.com notclaude.ai example.workers.dev test.pages.dev test.r2.dev
        customer.cloudflare.com tenant.amazonaws.com tenant.cloudfront.net tenant.run.app
        amazon-adsystem.com cdn.fastly.net example.akamaized.net steampowered.com
        name.local router.lan localhost a.home.arpa
    """,
}
