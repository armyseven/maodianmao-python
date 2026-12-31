"""唯一入口。

桌面：起 HTTP 服务，浏览器访问 http://127.0.0.1:<config.PORT>
Android：HTTP 服务跑在后台线程，前台用 Toga WebView 加载同一地址
（Toga WebView 只接受 http:// / https://，不接受 file://）。

端口走 config.PORT，不要写死 —— 「锚点猫」8780 和旧 PyLearn 8770
必须错开，否则两个 App 同时装会互相抢端口。
"""

if __name__ == "__main__":
    from pylearn import config
    from pylearn.server import serve

    serve(host="127.0.0.1", port=config.PORT)
