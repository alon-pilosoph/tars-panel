# The firmware's protocol

TCP, port 8790. One client at a time; lines end with `\n`.

The panel speaks first, with a nonce that's new each time:

```
panel   tars-panel 1 5b0c...e1
client  auth <HMAC-SHA256(key, nonce), in hex>
panel   ok
```

or `failed auth`, and it hangs up. The key is `PANEL_KEY` in the firmware's `secrets.h`; the nonce is used as the text
it's sent as. `1` is the protocol's version.

Then, as many as you like:

| Client | Panel | |
|---|---|---|
| `frame`, then width x height x 3 bytes | `shown` | rows from the top, RGB, 8 bits each |
| `clear` | `cleared` | all off |
| `keep` | `kept` | what's shown is still wanted |
| `state` | `state <0-255>` | how bright it is; 0 when its buttons turned it off |

Anything it can't do is answered `failed <why>`.

An hour after the last `frame` or `keep`, the panel goes dark by itself. A `frame` while it's turned off with its
buttons turns it on again, so check `state` before going on with an animation.

The key keeps others on your network from using the panel. Frames themselves aren't encrypted: don't show what
someone on your Wi-Fi mustn't see.
