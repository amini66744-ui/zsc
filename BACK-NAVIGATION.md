# Back navigation in the Android shell

The web pages no longer call `ZSC.close()` from their own back arrow. That call is what
sent the user to the app's first screen instead of one step back. Each page now exposes
`window.ZSC_BACK()`, which does a real history step when there is one and otherwise
opens the matches screen.

For back to behave the way it should, the shell has to do the same thing:

## Hardware / gesture back

```java
@Override
public void onBackPressed() {
    if (webView.canGoBack()) {
        webView.goBack();          // one step back inside the app
    } else {
        moveTaskToBack(true);      // leave the app; do NOT load the start screen
    }
}
```

## Toolbar arrow

The arrow must run the same code path:

```java
toolbarBack.setOnClickListener(v -> onBackPressed());
```

Do not call `loadUrl(HOME_URL)` or `finish()` from the arrow: both are what make it feel
like a jump to the start.

## Optional: let the page handle it first

If the page needs to intercept (for example a half-filled form), call the hook and fall
back to the WebView history:

```java
webView.evaluateJavascript(
    "(function(){ if (typeof window.ZSC_BACK === 'function') { window.ZSC_BACK(); return '1'; } return '0'; })()",
    value -> { if (!"\"1\"".equals(value)) onBackPressed(); });
```

## What to check on the device

news list -> matches -> match page -> back -> matches -> back -> news list -> back -> app
leaves. No step may land on the app's first screen out of order.
