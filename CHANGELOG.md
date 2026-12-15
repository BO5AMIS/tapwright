# Changelog

## 2.2.0, the Reach Update

Two things an agent couldn't do on a real phone. Runner 15 as before.

- An agent can touch a system layer when a person allows it. A timer's or a call's pill in the Dynamic Island, a
  notification banner, Notification Center or Control Center over the app refuses every touch under it (`covered`,
  `force` included), so an agent asked to close a ringing timer's pill could not. Now `tap` or `long_press` with
  `system: true` and a point asks a person first, the same way a person's OK was asked before 1.7.5: in the host's
  dialog when the agent's host has one (the call waits, up to 120 s), else in the live view (the call answers
  `needs_confirmation` and goes through when it is made again after they allowed it). A decline is said, and the same
  touch isn't asked again for a minute. An allow is for the point, the kind of layer the person was shown and the agent
  that asked: another agent's call, or another kind of layer there by then, is asked anew. The request and the answer
  name the layer by its kind and where the touch lands, never its text. Without an OK nothing changes: the refusals now end by saying how to ask.
- The touch goes through the phone's runner with no front check. That check is what refused every touch under the
  layer; the runner's own touch is one the system takes. Before the touch the phone is asked whether something of the
  system is at the point (where the app is, nothing is asked and nothing touched) and asked again after the OK (gone:
  nothing is touched).
- When the touch brings another app to the front, the answer says which one and to go back with `open_app` (also when
  a later step of a `run` failed). Its screen is answered as any other: an app list (`--apps`) is a hint only.
  When the phone couldn't say which app was in front before the touch, the answer says so and names only the app
  in front after it, unless that is the app the agent's last answer showed (nothing was opened).
- A notification's or a call's banner (one that stayed past the read's 8 s wait, or any with privacy off) is no
  longer touched by an ordinary touch, with privacy on and off, whether the agent's list showed it or the action's own
  read found it (the aim wasn't in the agent's list): a tap, long press or any other touch aimed by ref, id, label or a
  `{text}` at the banner's own element (or one inside its frame) is refused `covered` (`covered: e1 is a notification
  banner's (the system's, over the app), not the app's, so nothing was touched; …`) with how to ask (`system: true`
  and a person's OK). Over the home screen the same (`… over the home screen), not the home screen's …`); its own
  icons and widgets are touched as before. Before, it opened the notification's app with no OK, and once the banner
  had gone a touch aimed at its words, label or id landed on the app (or the home screen) under its old spot.
  Control Center's tiles, Notification Center's rows and an alert's buttons are as before.
- A read that is only a banner's tree over the app (SpringBoard's banner, or a call's) is never a match for
  `wait_for`, a step's `if` or `expect`, nor proof that something has gone: the poll can't tell, and the wait goes on
  (`timeout` at its end, saying a banner was over the app, or over the home screen; an `open_url` step's `expect`
  too). Before, a banner whose words matched met the wait at once with privacy off, and after the read's 8 s wait
  with privacy on.
- `explore`, a repair, a replay, a saved route and a journey's own moves never ask and never touch a system layer, and
  a dry run asks nobody. A phone kept for testing still asks, unless its owner starts the service with
  `tapwright serve --system-touches free` (the owner's flag alone; no call can set it). `--lazy-tools` and `--no-hints`,
  whose tap has no `system`, don't tell how to ask.
- The owner's privacy switch: `tapwright serve --privacy on|off` (also saved by `tapwright service install`). `on`, the
  default, is everything as before. `off` is for a phone whose owner accepts that notifications reach agent
  transcripts: the top-band rule is off (text at the top is listed as read, no 8 s proof, no black paint in pictures),
  and system layers are read and listed like any screen (a notification banner over the app, a pill's layer,
  Notification and Control Center, the lock screen). A layer over the app is still found, and its lines are listed
  after the app's under `System`, with no refs: they are never touched by their words nor matched by `wait_for`,
  `if`, `expect` or `back`, and a touch under the layer is refused `covered` as before. The passcode rules, unlock
  limits, explore's and a repair's skip floor and the touch-safety checks stay, and a system touch still needs a
  person's OK unless `--system-touches free`. Each agent's first answer (a refusal too), the live view, `service
  status` and `doctor` say `Privacy: off (set by the phone's owner)`, and `service status` says when the running
  daemon's `--privacy` or `--system-touches` isn't the service's. Only the person starting the service sets it: no
  tool argument, MCP flag or thin-call flag can.
- `back` closes a sheet by its close control. A product page shown as a sheet, with a round X in its top-left corner and
  no back button, wasn't closed by `back`'s edge swipe. The order is now: the app's back button, then the sheet's close
  control (a label exactly Close, Dismiss or an X, or an id whose last word is close or dismiss and that names no
  banner, chip, filter, tab or delete; in a known sheet's own top corners, where its top bar's Done counts too, or on an
  ordinary screen only alone in the top-left corner), then the sheet's other ways out or the edge swipe, then, when the
  swipe moved nothing, a pull down by the sheet's grabber. On a screen whose elements were read in part, the close
  control comes from the agent's last answer. One small X alone in the picture's top-left corner (also on a slow app's
  picture view), when no back control shows, is never tapped: a picture can't tell whether a field holds typed text, so
  `back` answers `no_action` with where the X is, and the agent taps it if nothing typed would be lost. An X in the middle of the screen, a search field's
  clear button, a tab, an alert's button or a system layer's is never taken, and a sheet with typed text in a field is
  never closed by its X (`no_action`, saying why; with no sheet known, a field anywhere on the screen counts). On a
  cut read after an answer that listed a sheet, only that sheet's own X counts, never one from the picture. The answer
  says what `back` used.

## 2.1.3

Small fixes the 2.1.2 reviews left for later, and tests that no longer depend on how fast the computer is. Runner 15
as before.

- `tapwright record-video`:
  - A finished recording is a plain MP4 with its index, and so its length, at the start. What was written while
    recording is copied into it without encoding again, so the pictures and their times are the same; every player
    shows the length and seeks well. If that copy fails, the fragmented file is kept (it plays) and the command says
    so.
  - A recording killed on a screen that stands still loses about the last second at most, as on a moving screen
    (before: about two seconds).
  - A recording that is still connecting to the live view keeps its file names: another run's recovery no longer
    removes its empty placeholders and records to the same name. A `NAME.<pid>.starting` file marks them while it
    connects.
  - The note about a frame list kept without its video says how to stop it: move or delete the file.
  - A finished recording that can't take its name (on Windows, a file another program holds open) is kept whole and
    the command says where, to save with `--recover`; before, the cleanup deleted it. A saved video whose frame list
    can't take its name stays saved, and its list is left beside it.
- The watchdog says an unplugged phone has gone after its grace of 60 s, not about 30 s later.
- When the app in front stops answering while a session starts (the screen's size, or the session's settings), the
  next session waits for the runner's heartbeat first, as it already did after the session's own start went
  unanswered, instead of queueing behind the stuck question.
- A `wait` of more than 5 s on an app that isn't answering still says afterwards when a notification banner took the
  touch before it.
- On Python 3.10 and 3.11, a gesture that is cancelled stops. Before, a cancellation that came just as a touch report
  was sent was lost, and a long drag went on to its end. The finger is lifted either way, as before.
- On Windows with Python 3.10, the check before a touch near the top of the screen measures how fast the phone answers
  with a precise clock. Python 3.10's usual clock there moves in steps of about 16 ms, so a quick answer could be taken
  for a slow one and the touch refused as `covered`.
- Tests that failed only on Windows with Python 3.10, because of that clock, no longer depend on it.
- The docs, the skill, the help and the MCP server's words now say plainly what the app list has done since 1.7.5:
  `--apps` restricts nothing (no call is refused for its app and no screen is held back), and `--dedicated` adds nothing
  to that. It only names apps where a tool needs one: a scheduled route's launch app, the one app `explore` searches,
  and on `tapwright serve` the apps whose bug pages keep their screen text and logs (`--dedicated`: every app's). Keep
  the agent to the apps you mean in what you ask of it. Nothing behaves differently.

## 2.1.2 (2026-12-03)

A hotfix for an app whose own accessibility gets stuck. On a shopping app every read timed out on the phone for hours,
whatever time it was given, until the app was closed and opened again. Tapwright made that worse: typing dropped the
connection, the watchdog said the phone was unplugged, `wait` didn't wait, and a touch near the top held the phone's
runner for 45 s. Runner 15 as before.

- Typing no longer drops the connection. The questions about which field has the keyboard's focus are asked once and
  for 8 s at most (before: 30 s, then asked again, and the silence counted as a lost line). When the app doesn't answer,
  `type_text` says the app is too busy to say which field has the focus, that nothing was typed, and to try again in
  about 10 s. From the second such refusal for the same app process, or when the app is already taken as stuck (see
  below), it says instead that the app's accessibility isn't answering and to close it and open it again (`close_app`,
  then `open_app`), and the app is taken as stuck: on the phone, retries 10 s later never answered in time either.
  After a question went unanswered, a new session waits for the runner to answer its heartbeat first.
- A stuck app is recognised: after 2 long (8 s) reads in a row of the same app process time out because its
  accessibility doesn't answer, `look {"elements": "all"}` first tries a 1.5 s read, and spends 8 s only when that one
  gives elements (other reads keep the existing limits on repeated 8 s reads). The look says plainly that the app's accessibility isn't answering and to close it and open
  it again (`close_app`, then `open_app`), since waiting never helped. Closing the app, or a new process of it (after it
  is reopened), starts afresh, and so do the background reads after a picture answer (they kept the old process's 10-minute stop).
- A touch near the top of a stuck app no longer asks the app's own point what is there (that question held the runner
  for 45 s). Only the status bar's clock is asked: a banner it sees is waited out as before, and otherwise the touch is
  refused (`covered`), since nothing else can prove that no notification is there. The refusal says the app isn't
  answering and to close it and open it again (`close_app`, then `open_app`). Touches lower down go as usual.
- `wait` waits. On an app that wasn't answering it answered `not_answering` at once without waiting; now it waits the
  time asked, then checks once.
- The watchdog no longer says "the phone has gone ... (unplugged?)" while the phone still answers over its own channel:
  it says the app in front has stopped answering, and to close it and open it again.
- `tapwright record-video` no longer loses a take when it is killed. A 9-minute recording started from an agent's
  background shell was ended 8 minutes in when that shell ended; it left an empty `take.mp4` and a `.part` file with no
  index that no player could open. Now:
  - The video is written as a fragmented MP4 (a fragment about every second, each written to the disk as it closes,
    by an encoder that holds no frames back), so even a killed recording leaves a file that plays up to about its last
    second. On a screen that stands still the last picture is written again each second, so a kill there loses about
    two seconds at most, never the time since the screen last changed. The finished file is a fragmented MP4 too; it
    plays in the usual players.
  - The frame list (`.frames.json`) is valid JSON after every frame. A finished one has the same form as before.
  - SIGTERM and SIGHUP (macOS, Linux), and Ctrl+Break and closing the console window (Windows), now finish the file
    as Ctrl+C does.
  - When it starts it says on stderr how to stop it and keep the file (on Windows: Ctrl+C or Ctrl+Break, or Ctrl+Break
    sent to its process group, since a SIGINT or SIGTERM from another program ends it at once there), and that a
    background shell with a time limit may end it first.
  - A recording to the same `--out` (or `tapwright record-video --out FILE --recover`, which records nothing) saves
    what a killed run left as `FILE.recovered.mp4` and `FILE.recovered.frames.json`, and frees the name. A `.part`
    from 2.1.1 or older has no index and can't be rebuilt; it is left in place, and the command says so. One killed in
    its first second holds nothing yet: it is removed, and said (`--recover` exits 0). A frame list left without its
    video (an earlier recovery saved the video but couldn't write the list) is kept and said, never removed. When the
    saved video's length can't be read (no PyAV), its frame list is left as it was rather than rewritten.

## 2.1.1 (2026-12-03)

Fixes from real use of 2.1.0. Runner 15 as before.

- A touch's answer is never made from the live stream's pictures from before it. While a slow app held the phone's
  runner, the stream stalled again and again, and a tap that opened a shopping app's search screen answered "No visible
  change": the pictures after the tap were old ones. Now a stall is noticed (a silence in the stream, or the stream
  reopened), and then "nothing changed" isn't believed: the answer reads the screen. On an app answered from its
  picture, a touch that showed no change in the stream is answered from the phone's own picture taken after it. The
  picture an answer sends is never one from before the touch: the touch's moment is when it goes out, after any wait
  for a banner, and a dry run or a call refused before its touch doesn't move it. The trace notes `stream_stall`.
- A tab bar's item is touched at its icon. Two apps ignored taps at the middle of a bottom tab (its label, low in the
  home indicator's strip) and took them at its icon. A touch on a tab-bar item, or on any element up to 100 pt tall that
  reaches into the bottom 34 pt, now goes a quarter of the way down its frame (at most 20 pt below its top). A point
  `{x, y}` goes where you say. A dry run names the point the touch would go to.
- A touch connection that reaches nothing is found sooner. After the cable was reseated, every tap was acknowledged
  and did nothing, and on a map with a ticking timer the safeguard never counted them, because the screen kept
  changing. Now every connect (the start, and each reconnect) opens the touch connection anew, and its first touch at an
  element that changes nothing opens it again at once. And an element touch is judged by its own box: changed there, it
  landed. The same in every picture after it is a miss when the screen was already changing before the touch (a ticking
  timer) or never stood still after it. On a screen that stood still, a change elsewhere that then stands (a count
  beside a "+" with no press feedback, a keyboard coming up for a field) still counts as landed.
- `alert` under a system pill no longer hangs. `alert text` while a ringing timer's pill was up took 35 s and dropped the
  connection. When the hit test at the status bar's clock finds a pill or banner there (a timer's, a call's, an
  alarm's), `alert` answers `not_found` at once, saying what is there, and asks nothing else (a dry run answers the
  same). The alert routes are waited
  for 5 s at most and asked once: their silence is a `timeout`, not a dropped line.
- `toggle` checks its verdict. A switch whose value says its state in words (`On`, `Checked`) reads so, on screen and in
  the list of what lies off screen. When its label or its row says the other state (`Checked`), or the picture shows it
  green while its value says off, the answer says both and asks you to look, never "still checked=false". Green counts
  only once the knob has finished sliding (a picture from at least 0.4 s after the touch with the switch at rest,
  waited for up to 0.8 s and only when the first picture shows green).
- `tap {"text": ...}` and the other target keys at the top level are refused with where they go: `tap takes text inside
  target, not beside it: write {"target": {"text": …}}`.
- A swipe or scroll right after the keyboard went down (Hide keyboard, a Done) waits for it to finish going: until the
  screen stands still, at most 0.6 s. A swipe had landed on a row while the list moved, and opened it.
- (2.1.0 last review L3) A password field read on one line with its label ("Password ••••••") counts its dots for the
  answer's words. L1, L2 and L4 are left as they were (L1 would ask the clock inside `wait_for`'s polls, which 2.1.0 ruled
  out; the review asked no change for L2 and L4).
- `look {"elements": "all"}` gets the long read (8 s) every time you ask. On a busy shopping app it often answered
  `Elements: none` and a second look a few seconds later read the whole screen: after a long read on the same screen
  had been cut, or a read had just been cut, or while the picture moved, it got 3 s, 1.5 s or no read at all. Now it
  gets the 8 s read once, from the start. When even that read is cut, a note says so: the app was busy; look again in
  a few seconds. When it gets no answer at all, no other read is sent behind it, also before any app is known.
- `type_text` into a field on a busy app no longer says "didn't take focus" too soon. Its tap had gone out, but the
  phone took 3.4 s to say which field had the focus, and that one late answer ended the wait. Now the wait ends only on
  a question asked after the field had its whole time to take the focus.
- `grants --revoke-all` dates its audit lines with the same clock as its revoke marks.
- The docs say what the code does since 1.7.5: no button word (Buy, Delete, Send, Post, Sign out) holds an agent's own
  touch or asks a person for it. Only `explore`'s and a repair's own moves are held, by their skip floor. The host's
  dialog is for moments that need a person, such as unlocking the phone.

## 2.1.0 (2026-11-30), "the Picture Update"

Slow apps answer from the screen's picture, and other apps' notifications stay out of the answers. Runner 15 as before.

- A `look` of a slow app answers from the screen's picture: the phone's own text reading (about 0.3 s whatever the app
  does), listed as `o` refs, with no tree read in the call. The answer says plainly what it is (`Read from the picture:
  …`), never `Elements: none`. It has no `Alert:` or `Keyboard:` line and no counts of what lies off screen: those come
  from the elements (`look {"elements": "all"}`). If the text isn't read within 1.5 s, the answer is the picture alone,
  with a line that says so. `TAPWRIGHT_PICTURE_FIRST=0` turns all of this off (the looks and reads of the elements, the 8 s read
  included), except the rule for text at the top: on a screen whose elements were read only in part, text in the top 220 pt still shows only once it is proven the app's own, which keeps a notification's text out of the answer (the rule and its known limits are below, under "Not covered").
- Which apps are slow: Tapwright keeps, per app, how its last three tree reads came back. An app is fast while two of
  them were whole within 1 s; it turns slow after a read that was cut, or two slow ones in a row. A fast app's look and
  actions are as before. An app with no record yet is read first with a 0.7 s limit: whole, the answer is as before;
  cut, the picture answers (about 1 s at worst, once per app). The record is kept in `~/.tapwright/app-speed.json`
  (bundle ids and read kinds only, nothing of the screens), so a restart doesn't make every app new.
- `look {"elements": "all"}` reads the elements and waits for them (the 8 s read for a slow app). Where the picture can
  answer, a plain look and an action's answer no longer make the 8 s read; `audit`, `wait_for`, `explore`, journeys,
  `drive`, `replay` and the look after `unlock` or after a permission prompt read the elements, never the picture.
  (Round PF3: `wait_for` a text answers from the picture too, see below.)
- After a picture answer, with nothing else going on (no call, no settle owed, not inside a `run`, the runner not held,
  nobody driving the phone or being asked to confirm), and only while that app is still in front, one tree read of at
  most 0.5 s may follow. Whole, and the screen the same before and after it: the next look uses it while the screen
  still looks the same and nothing was done since (it lists the elements, with a note saying when they were read), and
  an id or label is found in it. Cut or slow: none for that app for 60 s, doubling to 10 minutes. A call that comes
  meanwhile waits for it 0.5 s at most; its first request can still wait a little longer when the app keeps the read
  past its limit.
- On a picture answer: touch an `o` ref, a `{text}` (looked for in the picture, after any settle a `look: false` action
  owed) or a point. An `{id}` or `{label}` is found in that later read while the screen is unchanged, else in one read
  of the tree as before; it is `not_found` without a read, pointing to the `o` refs, only when the app is proven slow:
  its last tree read at the normal budget was cut, less than 2 minutes ago, with no whole read since (round PF2b; a
  cut 0.5 s short read or the probe proves nothing). After an action with `look: false`, the next id or label reads
  the tree as before.
- An action on such an app answers with what changed in the picture's text (`+` and `-` lines with `o` refs; a line
  read with a letter or two otherwise keeps its ref), or the whole text when most of it is new, and with the picture
  after it unless `screenshot: false` (as on a screen whose elements weren't read). `brief` cuts it to 12 lines.
- Another app's notification text is kept out of answers (rounds PF2, PF2b, PF2c, PF2d, PF2e). On iOS 26.5 the route can
  name the app while a banner shows, and a picture answer would have listed the banner's sender and message. The rule:
  text in the top band of an answer made from the picture (the status bar to 220 pt; 120 pt in landscape) is shown only
  once it is proven the app's own, and is otherwise cut and painted black in the picture sent. Proof is one of (round
  PF2d, PF2e):
  - the app's own elements say those words at that place: an element of a whole tree read of the app (a look's or an
    action's answer, `look {"elements": "all"}`, a fast app's look; a look's only when the front route named that app,
    and never a tree that held SpringBoard's banner) or of the short read after a picture answer while the screen is
    still the one it was read on (not one that held SpringBoard's banner). Its label, value (never a password field's)
    or placeholder says the line's words whole, or one line of it does (a label with line breaks), never a part of a
    longer label; and its frame holds the line's whole box. Only keyed digests of those words are kept, never the words,
    and only those of the app's latest whole tree answer, until any action (round PF2f: words of an earlier screen prove
    nothing on a later one), and each only while the picture around its element (12 pt around its frame) is still the
    one the tree was read on (round PF2g: a banner come over a header that says its sender's name, with no action
    between, is not proven by the header; with no stream frame from the read to compare, or in landscape, the words
    prove nothing and the age rule decides);
  - the age rule: the same text at the same place seen in every one of your reads of this app from its first sighting,
    8 s or more before, with no sign of a system layer, and proven as a group: a line with a line of the band within
    40 pt of it that isn't proven is not proven either (a second banner of the same sender brings a new preview under
    the old sender's line: both are cut, and the sender's line is seen anew with it). One letter read otherwise, on a
    line of 6 characters or more, doesn't end the sighting, but each reading ages by itself (round PF2f): a reading
    proves only 8 s after its own first sighting, so a title misread once shows again when read right, and a second
    banner one letter from the first ("4 new messages" after "3 new messages") is new words that wait their own 8 s.
    Reads that are no
    answers count: `wait_for` and a step's `expect` polls, `back`'s and a `{text}` touch's reads; an answer read from
    the app's whole tree counts too (a sighting lasts across it only where its elements say the line). 8 s is one
    constant with the carry's 8 s, a hit test's 8 s and the touches' banner wait. Another agent's reads prove nothing
    for you;
  - a touch of yours aimed at the line's box (the line of your last answer, or the element with an action, holding the
    touched point; no taller than 80 pt) and the line stands in the place of one that was there (about its size and
    length) on a screen that stayed: a button's own words or a count changed by your tap. After a touch that opened
    another screen it explains nothing; when one new line beside it is unexplained, neither is the line in its box;
  - the text you typed, inside the field you typed into.
  A sighting, proven or not, is forgotten when a read of the app doesn't show it at its place (proof doesn't outlive the
  line: a banner proven once is no permit for its sender's next one), when a sign's region covers its place or comes
  within 40 pt of it, and every sighting of every app when a read finds Notification Center, Control Center or the lock
  screen. So a first look, and the first answers after a tap that opens another screen (or goes back to one), show no
  text of the top band unless the app's elements say it; it shows from the first answer 8 s later (`Note: text at the
  top isn't shown until it's proven the app's own (the app's own elements say it there, or it stays at the same place
  for 8 seconds or more) …`; `Note: text appeared at the top; …` when it appeared while the rest stayed). On a fast app
  read whole, `{text}` on the top's text works as without picture first when an element says it (a field's placeholder), else once
  the age rule proves it.
  The signs of a layer only ever cut more, and a read with one proves none of its lines. They are judged on the very
  picture the text was read from (the runner sends both in one request), never on a stream frame from another moment:
  - the hit test at the status bar's clock, asked at most once a call (never in `wait_for`'s or the keyboard's polls,
    not while the runner waits on the app, not in landscape, and for 5 minutes not of an app whose own element answered
    at the clock point in a whole picture read of it, the front route naming it: its status bar is hidden (only that
    answer marks it, a read that asks nothing never renews it, and a read of the app that shows the status bar's own
    time ends it at once); another
    process's element there, Spotlight's or Siri's, marks no app, nor does a slow "no element answered", which a layer
    coming in over a slow app gives too). SpringBoard's whole screen there is Notification or Control Center; a timer's,
    an alarm's, a call's or a banner's frame there is cut with the band, and keeps being cut down to its bottom while
    the clock gives no word (the runner held, landscape, a poll, an app whose clock isn't asked), with no time limit,
    until the clock answers again; so is the whole band after an answer read from the tree that held SpringBoard's
    banner. Both, and the carry below, last across answers read from the tree (`look {"elements": "all"}`). A slow "no
    element answered" there sets the hold the touches' hit tests set; a silence there sets no quiet time;
  - a touch's own hit test that said "banner over" in the last 8 s, with the frame of what it hit (when that region
    now holds only the app's lines of your last answer, the banner left: it no longer counts);
  - a banner's plate in the picture (a panel whose two sides sit 8 to 12 pt in from the screen's edges, judged at one
    pixel per point): one that starts where a banner starts (by 72 pt) counts whatever its contrast; one lower down
    (an app's own card) only with new text inside it;
  - the lock screen's large centred clock (also read without its colon) with a short line centred on it just above or
    below (its date, in any language), or with SpringBoard's "over" at the clock: Notification Center, and nothing of
    the screen is shown. An app's own large time alone never hides its screen; a date line alone never decides;
  - the lines of your last answer's layer still there (by their words anywhere in the band: a banner read while it
    slid in sits lower next time): for 8 s from when a sign last saw the layer, and after that until an answer's clock
    question says SpringBoard's own status bar answers there (no word: they stay cut);
  - text that appeared in the band since your last answer of the app (also after `look: false` actions and a `run`'s
    steps) while the rest of the screen stayed, that your own action doesn't explain. A line in the place of one
    before, about its size and length and alone (a count that changed), is no such sign.
  - No picture of the text's moment at all (a runner that can't send one): nothing in the band is proven, with `Note:
    the picture the text was read from couldn't be had …`.
  An answer whose text wasn't read in time, or that found Notification or Control Center, keeps your earlier answer as
  what the next one compares with. No hit question is asked at a layer's place (it would go into a slow app's
  accessibility and hold the runner). Cut lines are never listed (no `o` ref, no `+`/`-` line), never matched by a
  `{text}` touch, a `wait_for` text or a step's `if`, never taken for the app's back button, never read as your typed
  text (the typed check reads only what is shown), and nothing of their words is kept (only a keyed digest, its length
  and the place). A `wait_for {gone}` text, or a step's `if`, while lines are cut can't be told (the time runs out as
  `timeout`, never `Done`); a `wait_for` for a new screen's title that no element says ends once the age rule proves
  it, so give it more than 8 s; a step's `expect` on a text with no timeout of its own waits up to 9 s, not 2, while
  your view is a slow app's picture and a poll had lines cut (else it ends at its 2 s; its note says so when it waited
  past 2 s). `back` whose corner control isn't proven
  yet says so (`unproven`), not that the screen has none. The answer says which: `Note: a notification or a system
  panel covers the top of the screen …` when a sign found a layer now, `Note: a notification or a system layer seen
  earlier is still taken to cover the top of the screen: the phone hasn't said it left …` while a layer found earlier
  is kept (a hit frame's, carried lines, SpringBoard's banner in a tree: waiting alone may not end it), `Note: Notification Center, Control Center or the lock screen covers the app …`
  (no line listed, the picture all black), or one of the proof notes above. The picture an answer made from the picture
  sends is that capture with the cut painted black (the lines proven the app's own keep their pixels); a cut-short
  look's (`ocr: true` too) is the capture its text was read from, painted the same way, never the stream's frame from
  before the judgement (if that capture can't be had, the answer has no picture); when the text wasn't read in time the
  band and your last answer's layer are painted on the stream's picture; an answer that judged nothing is painted with
  your last answer's layer and the whole band; a picture whose sides don't run the screen's way is painted whole. A fast
  app's picture (read from its tree) is painted too while a sign stands: a hit test's "over" of the last 8 s (its frame,
  else the band), or SpringBoard's banner in the tree or over the app as it was read (the band); and, with no sign, a
  banner's plate found in that picture itself (its box); a layer kept across answers read from the tree is painted on
  their pictures too (the band, down to its bottom). The live view to the
  person is not changed. An `o` ref a layer covers now is refused `covered`; a `{text}` not shown while lines are cut is
  `not_found` with the same words whether or not they hold it.
  Not covered: a banner no sign sees that stays 8 s or more at the same place (a persistent banner, one the person
  holds, an ordinary banner over an app where its plate isn't found, a call's banner while no clock word comes:
  landscape, a held runner, an app whose status bar is hidden) shows from the read 8 s after its first; two banners of
  one sender whose lines are all alike, or a one-line banner that repeats the last, at the same place, with no read
  between that missed them; a banner's one read line about a title's size in the box of a title you touched, on a screen
  that stayed, shows as your touch's change; a layer's line carried as such, a hit frame's layer and the band after
  SpringBoard's banner in a tree stay cut while no clock word comes (landscape, a runner held, an app whose status bar
  is hidden), also over the app's own text, for as long as that lasts; a tall layer's text below the band with no hit
  frame known (a timer's banner arriving while the clock can't be asked); in landscape no plate and no clock are looked
  for (only the rule and the appeared lines); an app that draws its own text where the status bar's clock is still gets
  its clock questions; pictures that judge no text with no sign standing (`filmstrip`, `compare_screen`, explore's and a
  journey's pictures) are sent as taken; the plate's thresholds and the 8 s are synthetic until the phone's frames and
  its plate miss rate confirm them. The cost: a title that no element says needs a read 8 s after its first, on a screen
  that stays and with nothing new within 40 pt of it, so an agent that moves on faster sees no titles of a slow app's
  screens (`look {"elements": "all"}` reads the app's own); a line read differently twice in a row, or missed once,
  starts again.
- Actions on a slow app read no tree of their own (rounds PF3, PF3b, PF3c, PF3d). After an answer from the picture of an
  app proven slow, and after your own actions with `look: false` since it (each step of a `run` but the last) while the
  app in front is slow (after your own `open_app` or `open_url` to another app, that app's own speed decides: a fast one
  reads its elements as before; one never read is read first with a look's short first-read budget, 0.7 s, and that
  read decides: cut, the app is slow and its picture's rules apply; whole, its elements'): their targets are then judged on a fresh picture read, never on the old one or a tree read (an `{id}` or
  `{label}` reads the elements, as before). Keys or a touch go only where you aimed; when that can't be proven, nothing
  is sent and the refusal says why:
  - `type_text` at a point, an `o` ref or a `{text}`: before the tap the runner is asked whether a field has the
    keyboard's focus. The keyboard is taken as down only when both say so: the runner (no field has the focus) and the
    picture, read, with no keys in it. Then the tap must bring a keyboard up in the picture, and that field is the one
    typed into, wherever the keyboard moves it. Otherwise (a field has the focus, keys in the picture, or either can't
    say) after the tap the field with the focus must be the one at your point (its frame), else `stale`, nothing typed,
    with `replace` or without; with the picture unreadable (or read with no line at all below the status bar: it
    witnesses nothing), nothing is touched, and with a field focused, or the runner unable to say, and no keys read, a
    point in the lower part of the screen where keys can be isn't touched either. After the tap the front is asked
    once: the front route must name the app you aimed at (in personal mode, a given one; iOS's process list alone, which
    can't tell a sheet over the app from the app, is no answer), else `stale`, `The tap was made; nothing was typed` (a
    tap that opened another app, or a sheet with a field over it, never gets the keys). A point on the keys or on the
    suggestion bar is refused `covered`, nothing touched: the keyboard's top is measured in the picture, its first row
    of keys, with the bar's 56 pt above it when the bar's words show there; a point inside the part of the focused
    field's frame above the keyboard is that field's, never the keyboard's (a frame that runs on into the keys, a text
    view laid out under the keyboard, counts only above the bar's 56 pt, words or none). `replace` (the default) clears
    the proven field, and an empty text with `replace` only clears it (`Cleared the field at …`); when the clear fails,
    or the phone can't say which field has the focus, the call is refused before any key (`replace: false` adds to the
    old text), and a refusal after the tap says the tap was made. The answer says `Sent N characters …, but the text
    doesn't show in the picture` when its picture after the keys doesn't show them (the status bar, the keyboard and its
    suggestions count on neither side, so the bar's word is never the typed text; the typed field's own lines above the
    keyboard always count, so a composer right above a keyboard with no bar is checked: the field's frame, or the
    tapped line's box when the phone gives no frame). Without a target: only with a keyboard in the picture, then the
    app you typed into named in front by the front route (asked after that picture read, right before the clear; never
    the home screen, the system over the app, a guess or no answer), and a field the runner says has the focus. A saved
    account's value is never typed there. In the box of the field typed into, a line that is the text typed, or ends
    with it (text added to the old; its last 8 characters for a long one; a text under 3 characters only when the line
    is just that), or a password's dots, is your own typing: it is listed and never taken for a notification. Any other
    line there (a banner's second line over a search field, with "2" typed) follows the top band's rule, and a text
    view's tall frame spares nothing by itself. Your typed line with a notification's unexplained lines appearing within
    40 pt of it is cut with them: the answer says `Typed N characters into …, but lines of a notification or another
    layer came beside it, so this answer hides the text with them. Look again in a few seconds; don't type it again.`
    The typing is forgotten at your next answer and counts only in the app it went into. By an `{id}` the answer's
    picture checks the text too.
  - `toggle` takes a switch from the picture only when it looks like one: a green track with a white knob at one end and
    no word inside (a green Add or Buy button, an On badge is none), under your point, or the one green switch on the
    point's row at the screen's trailing end. Touched, the answer says `Tapped the switch at …; it no longer shows green`
    only when the picture right after the tap and the answer's own picture after the settle agree; else `look to check
    it` (a switch the app turns back is never said off). Anything else, and when the picture's text can't be read to
    tell a button from a switch: the tree is read once, and a label's point takes the one switch on its row (also when
    the app turned fast since your picture answer); on a read that was cut the refusal says to tap the switch's own
    point. That one read must be of the app you aimed at (else `stale`: another app's switch is never said to be
    "already" anything). Turned on is said only where the picture showed no green before the tap. By an `{id}` or
    `{label}` the state isn't claimed.
  - `scroll` at a point or an `o` ref drags through it (at its height for left and right, at its x for up and down, as
    `Scrolled the screen left at y 650.`); `to: "end"`/`"start"` stops when a drag leaves the picture as it was; `to:
    "target"` with a `{text}` drags until the picture shows it (`not_found` when the screen stops moving first, or when
    `index` is past its matches); each of its reads is asked about the front before and after, as `wait_for`'s: another
    app in front is `stale`, its text never said.
  - `back` taps the picture's own back control (the rule below, under the fixes first built as 2.0.4). With none in the picture it no longer swipes from the
    edge: `no_action`, nothing touched, saying to tap the screen's back control (a sheet's Cancel or close) by its `o`
    ref or text, or to swipe from the edge yourself if the app has none.
  - `wait_for` a text and a `run` step's `if` (or `optional`) on a text poll the picture's text while the app is in
    front (asked before and after each read, in one turn, for a `run`'s `if` too), and the answer comes from the picture; `gone` needs two reads
    in a row without the text, and a notification cutting part of the picture leaves it undecided. An id or a label
    keeps the tree.
  - No landing polls after a toggle or typing, no read for a swipe that is a touch, no reflex read where the app
    declares none, and a `run` step on such an app learns no place.
  An app that reads fast again by then: a point of `type_text`, `toggle` or `scroll` reads its elements (cheap now) and
  acts on the one under it. A fast app's actions are as before.
- Round PF4 (the first phone session's findings):
  - A top line is also proven by its own pixels (finding 3). The top-band rule's age proof was for a group: a line
    with an unproven line within 40 pt was not proven, and any sign within 40 pt started it again, so a header beside
    a promo that turns every few seconds showed in 1 look of 10. Now a line that has held still 8 s is proven by
    itself whatever its neighbours do: the same words, its box within 4 pt, the picture 6 pt around its box alike, in
    reads at most 3 s apart, or further apart while the live stream's own frames (no picture is asked for) showed its
    place still: at least one frame per 1.5 s of the gap, each alike around its box with the stream's frame at the
    read (the newest when its picture was taken, at most 1.5 s old; round PF4d: not the first frame after it); no
    frame at the read, too few frames, one unlike frame or one of another size or turned, and it starts again, as
    before. Which app a frame shows can't be known from the stream: a line's run goes on across frames of another app
    in front whose place there looks the same (not covered). Lines stacked as one block of text (less than 12 pt
    between their boxes, and left edges within 4 pt or (round PF4d) heights within a factor 1.3: a banner's sender
    over its preview, also a right-aligned preview under a name or one whose box starts after an emoji) hold still as
    one: a new or changed line in the block starts every line of it again, so a second message under an unchanged
    sender restarts the sender too (a line's box holds its letters' room above and below, so the new preview need not
    touch the sender's own pixels). The header beside the promo stands at another left edge with a taller promo line,
    and proves alone (the factor is to be measured on the phone). A line that came new to the band with a layer's sign
    (a banner's own lines), a line the carry holds and a line inside a banner's plate keep the group rule, also after
    a pause between reads; (round PF4d) a line younger than 8 s that nothing proved, of about one size (1.3) with a
    sign's own line and within 40 pt of its region (for the carry: of a carried line), is taken into that layer, cut
    and carried with it (a banner's sender beside a line of it the OCR read late), while a line proven before the sign
    (the header already shown) is untouched; a line that isn't holding still drawn into another's box (a
    banner's line over a field) keeps that one from proving. A line that holds still since a read proved it, or that
    proves so, is in no region of text that appeared or of the carry: a promo's new lines beside a header no longer
    cut the header. Inside a banner's plate only a line proven since it began holding still stays shown: holding
    still alone never lifts a line out of a plate. The hit test's layer, a kept one and Notification or Control
    Center cut it all the same. The age rule's assumption stands: no banner rests 8 s unchanged.
  - The carry lets go once the pictures show the banner left (finding 1). After the last banner the top stayed cut for
    minutes, and came back with no banner at all: a promo turning in the band made "text appeared", the lines beside
    it that weren't proven yet were taken for the layer's, and each later look that showed them carried the cut again;
    only the clock's SpringBoard word let go, and it never came on that screen. Now the carry lets go of every line
    once the band below the status bar is again what it was in the last picture before the carry's first sign (the
    banner left; compared at the stream thumbnail's coarseness, 3 points to a pixel), after it was seen otherwise
    since that sign (round PF4d: a return needs a departure, in a read or in a stream frame, compared with the
    stream's frame at that last picture; the last picture before the sign is one with no sign and no line in the band
    younger than 8 s, so a first look that may already show a banner nothing signed is none) and then held still 8 s
    with no sign (between reads more than 3 s apart, witnessed by the stream's frames as above), and of a line the app's own
    whole tree read says at its place, the picture there unchanged since. No line is let go by its own stillness, and
    no other change of the band counts: a band that never changed since the sign (a banner that stays, a call's
    card, a timer's banner at rest), a banner that slid in during the read that found it and then rests, a banner
    that grows, or the app's promo turning (with the banner or after it) stay cut until the clock's SpringBoard word,
    a whole tree read showing the line, or `look {"elements": "all"}`; so does a carry with no picture kept from
    before its sign. A line let go is still cut until proven.
  - A look (or an action's answer) on a slow app while SpringBoard is over it took 8-12 s: a 3.8 s tree read that
    SpringBoard answered, then the wait for the banner to pass. It now answers from the picture at once (the front
    route, the clock, a shot, the text and the front again: on the phone's numbers 1.5-2.8 s, not yet measured) when
    something shows a banner there: the hit test at the status bar's clock gives a frame (Notification or Control
    Center's whole screen lists nothing), a touch's hit test said "over" with a frame in the last 2 s, or the phone's
    own shot (about 50 ms) shows a banner's plate; and only when every line below the top band is one your last
    answer from the picture of the app listed at the same place (within 4 pt, the same words), and (round PF4d) every
    line that answer listed below the band is read again there, at least one: a layer that hides the app and shows no
    text below the band (a photo in an expanded notification, Control Center's tiles) is read from the tree. A banner
    shows that a
    banner is there, not that only a banner is: anything else below the band (an expanded notification, Notification
    Center's cards, an alert's buttons), or no such answer before, and the tree is read as before (an alert gets its
    `Alert:` line, another app's screen is withheld). The top band is cut with its note, and the agent's record says
    the system is over the app. A banner that comes while the text is read answers so too when that picture shows
    its plate, under the same limit. With nothing that shows a banner (an alert, a sheet) the tree is read as before
    and no text is read for it.
  - A read that finds a notification banner over the app waits for it 8 s at most by the clock, the tree read's wait
    and the front question's after it together. Each round of those waits asks the phone (a tree read, the process
    list), and only the sleeps between were counted: a swipe from the top edge that opened the App Switcher answered
    after 46.5 s (26 s and 16.7 s of "8 s" waits). The bound is 8 s and one round: the round under way when the time
    is up still ends (on the phone's numbers about 8 s plus 1.4-4.7 s).
  - What the still tracker keeps between answers holds no text of a line: its sets name lines by a keyed digest of
    the words (this process's random key) and the box, the whole of it is dropped once the read is judged, and a
    detector's own line keeps no picture of its place.
- Round PF5 (the second phone session's findings and the release review):
  - A look under a banner answers from the picture again (it took 5.6-12.9 s on the tree). The screen below the band
    is compared with your last answer by one rule both ways: every line there read again within 4 pt with the same
    words (a letter read otherwise counts when the digits are the same, and the line is then listed by the words
    you were shown, never by those read now), and nothing there it didn't list. A line lying across the band's edge,
    which the phone's text reading has in some reads and not in others, is cut with the band and asked nothing. And
    after an answer the tree made (its text listed as `o` refs), the next look under the same banner compares with
    those lines, so one slow look no longer makes every look after it slow. Still read from the tree: the first look
    of the app, or a screen that changed below the band while the banner shows.
  - A still header shows once it held still 8 s even when the phone's text reading drops one of its lines now and
    then: a line missing from up to two reads in a row, within 6 s of the read that last read it, its picture
    unchanged there, keeps its age, and it no longer counts as text that appeared when it is read again. Missing longer, or its place changed, and it starts again.
  - A timer's banner (a pill at the top, but its hit frame 490 pt tall) no longer hides the top half of the app: where
    your last answer's lines are read again inside that frame, the layer ends above them: that answer is cut down to
    the top of the first of them. Any other line inside the frame below that top (the layer's own, or the app's that
    changed), or no such line, and the whole frame is cut as before. The layer kept for later answers is still the
    whole frame: an answer with no clock word (its text not read, landscape) is cut down to its bottom.
  - With `TAPWRIGHT_TRACE=1`, each look writes a trace line: whether the picture or the tree answered, the top band's
    cut (why, how many lines, how far down, whole or not), and for a look under SpringBoard that went to the tree,
    which check sent it there. Never a line's text.
  - Release review: a read cut at a limit under 1 s (the 0.7 s first read, the 0.5 s read after a picture answer) no
    longer counts as cut in the app's speed record: it says nothing of the 1 s rule. So an app that reads in 0.5-1 s
    turns fast again at its first whole read. A picture answer's `o` refs belong to the screen as it was before its
    read: a person's or another agent's action meanwhile makes them stale.

- CodeRabbit's review of the pull request:
  - Privacy: a tree look with `ocr: true` cuts its text and paints its picture by the layer your last picture answer
    kept (a timer's frame, the carry), as a picture answer does. A line whose box begins in the top band is the band's
    whatever its centre (an app's own large time starting there now shows once proven, 8 s later). No pixel of a cut
    line is restored with a proven line's box beside it, and a cut line across the band's edge is painted below it too.
    A timer's frame whose text is cut at your app's first line read again inside it is painted down to its bottom in
    the picture, the lines listed there keeping theirs. A run of a top line ends at the next read when the stream saw
    its place change between, however short the gap. When a touch near the top was taken by another app and the app
    is opened again, the answer's picture is the app's, never the other app's capture. The lock screen's clock is
    judged by the displayed height (landscape) and with a date beside any centred large time.
  - Touches: after the wait for a moving target, another control at its place with no id (Save turned Delete) is
    refused `stale`, never tapped by its role and frame; a ticking label (digits) still is. An action's lookup takes
    the tree read after a picture answer only with its app in front. A picture-only toggle takes the switch at the
    row's end only when its track holds the row's middle, and two switches one above the other are told apart.
    `scroll` to an id or a label on a picture view goes by its element, never a picture search. A label or text is
    matched as written before Arabic is folded (two words that fold to one are told apart); words that fold to nothing
    never match an element with no label.
  - Answers: a picture diff says a line whose digits changed (a total), never takes it for a misread; new dots never
    prove typing (a loading line of dots over a field looks the same), only said, unconfirmed; typed text that folds to nothing is checked, never said to show; `wait_for {gone}`
    can't be told while a layer's sign stands; a submit-only typing says "Pressed return"; a dry run of a scroll to a
    text already on screen answers as a dry run.
  - Reads: a look's or an action's read that opted out of the 8 s read never sends one after another app's retry; the
    phone's text reading retries without languages only within what is left of its limit; the short read after a
    picture answer plans no later read by the app it found in front; the banner wait logs its last verdict without
    asking again.

### Also in 2.1.0: the fixes first built as 2.0.4 (never released on their own)

Four findings of a phone run on a shopping app (2026-11-28).

- `back` no longer swipes from the edge when the screen's own back button was in your last answer. Its own read of a busy
  page is often cut; the button is now taken from your last answer's elements while nobody acted since, the app in front
  is the one it showed and the picture around the button is the one it was read against, else from the picture's text (a
  chevron pointing toward its corner's edge, or "Back" / "رجوع" / "عودة", in a top corner, never the status bar's,
  never under a banner); your last answer only when its read was whole. Both top corners are looked in: a right-to-left
  layout has its control in the top right one. The swipe starts at the right edge only when the back controls found
  are all on the right, never because the screen's words are Arabic (an English app with Arabic product names kept its
  back on the left; a swipe from the right edge on a list is a row's trailing swipe). A swipe on a cut read that leaves
  the settled picture as it was says `no_action: the screen didn't change`, not a success.
- `type_text` without a target on a screen whose elements weren't read sends no key unless a keyboard shows (the read's
  keyboard, or its keys in the picture's text) and says `Sent N characters, but the picture doesn't show the text`
  (look before typing anything more: this path can't clear a field) when the typed text isn't there afterwards. It
  answered `Typed` while no field had focus. A value the field shows regrouped (a card number, a phone number) answers
  `Typed` with a note (2.1.0: a password's dots are never proof, see above); a picture that couldn't be read is said so. Two picture reads at most.
- A tap by text is no longer refused `closing the keyboard opened another screen` on the screen it was made on. After the
  keyboard closes, "another screen" is judged by the picture above the keyboard when a read was cut, not by a cut list.
- A tap by the words an empty field shows (its placeholder) finds the field, after its label and value; a placeholder
  shown in the picture can be matched there too. A field holding a value doesn't match by its placeholder.
- The phone's text reading defaults to English and Arabic (`TAPWRIGHT_OCR_LANGUAGES` unset; empty means Vision's default).
  `wait_for`'s fast polls read the default with no languages and stay fast; a read the phone answers with its language
  error is made again without languages, that read only. Text matching folds Arabic: short vowels, tatweel and bidi marks
  left out, alef and kaf forms one, Arabic-Indic digits as ASCII; alef maqsura and ya, ta marbuta and ha (word pairs such
  as على and علي) only when nothing matched as written, and only to one thing.
- A button tapped as it appears (a summary's Done sliding in) no longer takes the tap and does nothing: an element touch
  waits, at most 0.5 s, for the picture of its target's own box to stand still for 0.15 s (an animation beside it
  doesn't hold it up). When it was still moving and the tap changed nothing, the answer says so and suggests one more
  tap.
- A change that shows after the 1.5 s an element touch waits (a selection's checkmark) is reported: the picture is
  compared once more as the answer is made, and a change found then is read, never `No visible change`.
- `type_text` no longer passes on WebDriverAgent's raw "stale element reference … not present in the current view
  anymore": it is `stale`, saying the field was redrawn and whether any keys went out.
- An in-app browser or a sign-in sheet that another process draws over the whole screen no longer blocks element
  touches near the top for good. The `covered` refusal names the process and says to look again; that view's own
  elements of a look made after it are touched, while the app's elements it hides stay covered (a point there is still
  refused, another process's sheet is covered as before, and once the sheet has gone a later one is refused again).
- An element of the app's own list is no longer refused `stale` because a banner the look saw over the app has gone;
  only an element of the system's part (an alert's button, a tile of a system read) is.
- `open_app` and `open_url` whose open went out but whose read of what is in front failed answer the open's success
  with a note (look before touching; don't open it again), never an error that invites opening a link twice. The next
  touch is refused until a look.
- The touch connection's safeguard also counts a tap at a point on a screen that stood still before and after it and
  changed nothing: taps had stopped landing while drags still moved, and a mix of element taps and a point tap never
  added up to the reconnect.

## 2.0.3

- An app that doesn't answer the hit test's question at its point holds the phone's accessibility. The question stays
  with it until the app answers (2.4 to 4.6 s measured on a shopping app's first seconds after it opened, more than
  80 s once on a video app's feed), and every accessibility question after it waits behind it. The service waits a
  known hold out (below), never repeats the question, and a hold that outlasts 12 s is answered `not_answering` with
  the connection kept (the next entry). A fix in the runner was tried and isn't shipped (runner 16: on iOS 26.5 Apple's
  own client lookup raises on every call, and the accessibility timeout doesn't bound the request); it is planned
  another way for 2.1.0. 2.0.3 stays on runner 15 (`tw-16.15.3.15`).
  Measured on a phone (iPhone 14 Pro Max, iOS 26.5, runner 15, 2026-11-28): a shopping app 1.5 s after a fresh open held for about 4 s, waited out, then tapped, the connection kept; a video app's feed, eight touches at its top over 20 s after a fresh open: the first 3.9 s, then 0.5 to 1.2 s, its list read whole after them in 0.6 s; a timer's banner over a system app, the home screen and the shopping app: refused `covered` after about 8 s, a flick sent it away; on runner 16 one point question held the shopping app's channel 3.4 to 4.6 s whatever the accessibility timeout (0.3 s or 3 s).
- A runner held by an app no longer costs the connection. On a video feed opened a second time, the runner stayed held
  after a touch for more than 80 s; the wait for it gave up after 12 s, its next question went into the held runner,
  was taken for a lost connection, and a reconnect and a new session followed: the tool call took 82 s. Now, when the
  hold outlasts 12 s, nothing more that needs the app's accessibility is asked of the runner and the line is kept: the
  call answers `not_answering` ("<app> is in front and isn't answering, so nothing on the phone can be read.
  close_app can still close it; then open_app it again.", the app named by iOS's process list), and a touch that went
  out says so first ("Tapped (x, y). ... couldn't look afterwards: ..."). Every later call first asks the status bar's
  clock once (under 0.5 s): when it answers, the call goes on as usual; when it doesn't, the call answers
  `not_answering` at once. `close_app` and `open_app` (another app, or the same one, which is started again, and its
  answer says so) go through iOS's process control, and `press_button home` as before, and the clock is asked right
  after them. The service's status says `not-answering` meanwhile, and the service asks the clock once every few seconds
  by itself, so the state ends when the app answers again with no call (a person who closed the app on the phone can
  use the live view again). A hold a call saw and didn't see end (a touch near the top refused slow at its 8 s limit,
  under the 12 s, every clock question meanwhile "no element answered") is carried to the next call as a hold: that
  call first waits out the rest of it, asking only the clock (about every 0.7 s, never two questions closer than
  0.25 s, the phone's turn let go between two so other calls, `close_app` and the service's own check get theirs),
  never the front question into the held runner, and goes on as usual as soon as the app answers. Only when the hold
  is 12 s old, counted from its first slow answer and not from the call, is it `not_answering` as above: a shopping
  app's hold of about 4 s is waited out, as before. And a front question that gets no answer while the runner answers
  the clock a slow "no element answered" is that state too, not a lost connection (the next look had been taken for
  one: a reconnect and a new session, 48 s); a fast one (the status bar being redrawn) says nothing of a hold, and a
  restarted runner ("invalid session") is never taken for one. Any wait for a held runner ends at the hold's 12 s,
  whatever another call does meanwhile.
- A system sheet over the app is named. A rating prompt's sheet (another process's whole screen over a system app) was
  refused at the top with "can't tell whether a notification is over the top of the screen": the runner had answered.
  Now: `covered: another app's sheet (<bundle id>) is over the screen; look again.`, and a touch by the picture's text
  that found it notes it.
- An `o` ref is touched only where its text still is. On a shopping app's home whose list was cut short, an `o` ref
  tapped 6 s after the look went to another control: the screen had moved (its search field's placeholder also changes
  every few seconds), and the picture check is off on such screens by design. Now a touch aimed by an `o` ref reads the
  picture's text once more right before it goes (the runner's text reading, 0.15-0.55 s, or this computer's when the
  look used it), and goes at the text's centre as read now only when the same text is within 12 pt of where the look
  read it. Gone, moved further, or the picture not readable now: `stale` (`o1 "..." is no longer where your last look
  read it (it is at (x, y) now); nothing was touched. Look again.`): it is never touched where it moved to. When more
  than 1 s passes between the start of that read and the touch (another call's read held the phone, a notification was
  waited out), the text is read once more right before the touch, which goes only when the text is still within 12 pt
  of where that first read found it; the check of what is in front and of a notification at the top then runs again
  after it, so it is the last thing before the touch. Once a touch: a scroll's later drags don't read again.
  `force` skips the check; `dry_run` runs it. The check's read is no look: the `o` refs stay.
- A touch near the top right after `open_app` with `look: false` no longer sends the phone back to the app before.
- A look's picture was refused "the phone is being unlocked" half an hour after the only unlock, twice, both right after
  a long read: the read's frame had dropped out of the stream's short history, and any unlock still remembered (an
  hour) made such a frame private. Now its own time stamp says when it came.
- A touch can no longer land in an app the agent hasn't seen. On a person's phone, an agent aimed two taps at points
  of a screen whose elements weren't read. A notification banner was over the top of the screen: the first tap opened
  the banner's app on a conversation, and the second landed on that conversation's call button and started a call.
  Nothing stopped either tap: the wait for a banner held only touches aimed at an element, and another app in front
  stopped only typing. Now, with a runner that answered route version 11 or later:
  - every answer that shows the agent the screen (a look, an action's answer, `open_app`, `open_url`, a `run` step
    whose `expect` found text, an id or a label) records what was in front then, from the runner and iOS's process
    list, asked as the read begins and again after it: an app, the home screen, or something of the system over an
    app (a notification, an alert, Notification or Control Center). When the two disagree, or the read shows another
    app, the record is "unknown" and the answer says so. A look taken while a notification may be down waits it out
    first, and if it stays the answer says so in its first line;
  - right before each touch goes out, the same question is asked again, and then whether a pause, a lock or a person's
    touch came meanwhile. The touch goes only when it finds what the agent was shown: the same app, or the home screen
    it saw (a point in its top 200 pt is refused there unless the hit test finds nothing of SpringBoard's at it, below:
    a notification over the home screen looks like the home screen), or the system over the app it saw, for a touch
    aimed at an element of that answer. A point on the system over an app is refused `covered`; in the top 200 pt a
    notification is waited out (up to 8 s) first. Another app is refused `stale` ("Nothing was touched; look again.");
  - when Tapwright can't tell what is in front (asked twice), the touch is refused `unknown_front`, nothing touched;
    on a screen where the runner can't name the app, `open_app` names it. A runner whose version question failed is
    refused the same way, never treated as an old one. No look yet: `no_look`;
  - `open_app`, `open_url`, `press_button` and `alert` change what is in front on purpose and aren't checked; a
    person's touches from the live view aren't checked; a `run` stops at a step that would touch an app no answer
    showed (a step that only taps doesn't look).
  What it costs: one question to the runner (usually a few ms) per touch and two per answer; iOS's process list only
  when the system is in front; a cut read of Control Center, Notification Center or an alert waits up to 8 s per
  answer. What it doesn't cover: a runner that answered a version below 11; the time between the last question and
  the finger (on the hands, the question's own answer, about 0.1-0.5 s with the system in front, then nothing until
  the touch); a notification over the home screen below its top 200 pt, and its action buttons.
- After an action that changed a slow app's screen, the read of its answer is planned with 8 s at once when the
  action's settle ended on a picture that stood still (the phone: 9.8 s, a cut 3 s read then the 8 s one, where one
  8 s read takes about 5). When the settle ended with the picture still changing (a feed), that read follows 2.0.2's
  rules. A read with no action before it (a look) still compares the picture with one a second older.
- A screen that is slow to read but does read lists its elements again. A shopping app's home screen (900 to 1,000
  elements) reads whole every time when given about 4 to 5 s, and never within the 3 s a read is given (measured on
  the phone, straight from the runner: with 1.5 s cut 5 of 5, with 3 s cut 5 of 5 after 2.7 s, with 8 s whole 4 of 4 in
  4.1-4.2 s, and by XCTest's snapshot whole 3 of 3 in 3.5-7.3 s; a second read at once 0.4-0.7 s). Each cut read put the
  app on the 1.5 s budget, so every look answered "0 elements: the screen's elements weren't read within the time
  given" for as long as the agent stayed there, and the agent worked from the picture's text alone. Now:
  - when the 3 s read is cut, the same read asks once more with 8 s (`TAPWRIGHT_TREE_LONG_BUDGET`, in ms; `0` turns it
    off), unless the stream's picture changed across the read inside a box of more than 60 % of the picture
    (`TAPWRIGHT_STILL_BOX`; the status bar and the screen's edge strips are left out): a playing feed changes all of
    it, while on the phone the heavy home screen's banner moved on over 36 % of it during a read, and a spinner changed
    before it. Nothing is asked of the screen before the read. When no fresh picture comes within 1 s of the answer,
    or none was kept before the read (a stalled stream, or one that is opening again), the 8 s read goes out; when the
    pictures can't be compared, it doesn't (counted as a video). Nor for an app the read can't name (no block could
    count it). Whole, it is the answer, with one note that the screen took long to read;
  - that app's next reads are given 8 s, never 1.5 s and never left unasked, unless its newest picture differs by more
    than that box from another picture at least 1 s older (something plays there: then 2.0.2's rules, and the app keeps
    its 8 s for its next screen). A warm read still takes what it takes (0.4-0.7 s);
  - an 8 s read that is cut, or gets no answer, is never asked again (one the runner gave up within its first quarter,
    with nothing to answer yet, is asked again within what is left of the 8 s, as any read is), and blocks that app's
    next 8 s read on the screen it failed on (another screen of the app still gets its 8 s; every screen of it only
    after three in a row that weren't whole, below), for longer each time in a row: for an app that never read whole
    with 8 s, 5 minutes, then 10, 20, 40 and so on; for an app that has, 1 minute, then 2, 4, 8 and so on (so one screen
    of it doesn't leave its readable ones unread for long); up to 6 hours either way. A whole 8 s read ends it. The
    2.0.2 rules apply meanwhile. The block holds across a reconnect to the phone (a service restart starts afresh);
  - a screen whose picture changes by more than the box across the read gets the same reads as in 2.0.2, plus a wait
    of up to 1 s (about 0.3 s on the phone) for one fresh picture after each cut 3 s read;
  - a read that could lead to an 8 s one, made while the picture stream has sent nothing for half a second (it closes
    30 s after the last call and is opening again), waits up to 1.5 s for a picture to compare; never while pictures
    arrive, and no read that can't lead to an 8 s one (a 1.5 s read, a read left unasked, a blocked app) waits for or
    looks at the stream at all, except in an app that has read whole with 8 s, whose reads first compare two of the
    stream's pictures (a few ms);
  - an 8 s read answered by another app's screen (a notification banner over the app) counts for neither app: the
    app it was for is read again as if it hadn't happened;
  - `TAPWRIGHT_TREE_LONG_PATH=direct` sends the 8 s read the direct way instead of XCTest's (for measuring).
  What it costs: the first look at such an app takes 3 s (cut), about 0.3 s for one fresh picture, then the 8 s read
  (4 to 5 s on the measured screens, 3.5 to 7.3 s cold by XCTest's snapshot), instead of 3 s that read nothing. After
  that, each screen change in it costs one 8 s read (4 to 5 s on those screens), instead of a 3 s read that is cut,
  unless the picture is still changing in the 0.3 s before the read (a video, or a read that follows the end of an
  animation that closely: then the 3 s read, the wait and the 8 s read, as on the first look). After every cut 3 s read
  of an app that isn't blocked, the answer waits for one fresh picture (about 0.3 s on the phone, at most 1 s). A feed
  can now cost 8 s reads too, when its picture happens to change little across a read (a paused video, a photo post,
  a moment between two videos) or no fresh picture comes (a stalled stream). Each costs 8 s, up to 13 s when it gets
  no answer. At worst, on a screen that never answers: in an app that never read whole with 8 s, 4 in the first hour
  (at 0, 5, 15 and 35 minutes), then about one an hour, then fewer, down to one every 6 hours; in an app that has, 6
  in the first hour (at 0, 1, 3, 7, 15 and 31 minutes), then about one an hour, then fewer, down to one every 6
  hours. Each app pays this on its own. The block holds only on the screens the 8 s reads failed on (the last four
  are kept, each blocked for its own time: going back and forth between two screens that both fail pays no 8 s read at
  each switch), until three in a row weren't whole: a screen whose picture differs from those by more than a quarter
  gets its 8 s read at once (a
  product page that never read, the app's own timeouts, blocked the whole app for 60, 120, 240 s: its readable pages,
  the home screen after a relaunch too, answered "0 elements", and the moment the block ran out the home screen read
  whole in 2.5 to 5.3 s); from the third in a row on, the block is the app's, as above, but only for an app none of
  whose 8 s reads has ever come back whole since the service started: one whole one proves some of its screens read,
  and from then on only the screens that failed are blocked (on a shopping app the path home, search, results tripped
  the app's block before results, which reads, was ever tried, and a whole session got 0 elements). A long read cut
  while the app was busy redrawing (XCTest lost its application element mid-read: "is not present in the current view
  anymore") isn't counted in the row; its screen is blocked as any, for a time that doubles as for any. `type_text`
  without a target reads its field with the normal budget only, never 8 s more before the keys, and that read, cut on
  an app that reads whole with 8 s, doesn't give the app the 1.5 s budget for later reads. A long read that comes back
  partly read (an element with a label, a name or a value, or more than five; not all of them) is no miss: it starts no
  block and counts nothing; on a still screen that only ever answers in part, each look then takes up to 8 s and
  returns that part. A page that never reads costs one 8 s read on each visit when the app's readable screens read
  whole in between (a whole read ends the block and its count) (a home screen's planned
  long read gave 46 of its 140 elements, blocked the app for 60 s, and the agent's tap by an id that read had listed
  answered "this screen's elements weren't read"). And a read is planned by the app the runner names in front right
  before it, not by the app of the newest read: an `open_app` from a slow app planned its answer's read with the long
  budget of the app that was left (10 s) and counted a miss against it. While a long read runs, the
  phone's runner answers
  nothing else: the live view's picture stands still for up to its time (the stream may reopen), and a person's touch
  waits for it. `wait_for` uses 8 s only when its own time left covers the read and 5 s more, so not with its default
  10 s timeout.
- `back` on a screen with no navigation bar taps the screen's own back control. A shopping app's search results have
  only `button "icBrutalBack" id=searchResultBackButton` in the top-left corner; `back` took 15.7 s there (a header
  strip read as a layer sent it the sheet's way: four reads, a tap into the middle of the results under the strip, a
  pull) and answered `no_action`. Now, when `back`'s own read is whole and exactly one control in the top-left corner
  (120 by 140 pt; 180 by 100 in landscape) takes a tap, has nothing drawn over it and means back and nothing else,
  it is tapped and named: `Tapped the screen's back button: ...`. "Back and nothing else": a label that is exactly
  "Back", "Go back", "Back button" or "Navigate back" (or Arabic "رجوع", "عودة"), or an id whose parts, without a
  generic ending such as `button` or `icon`, end in `back`, not after a word like call, send, play, cash or camera.
  "Call back", "Back camera", "Back up", `callBackButton` and `playbackButton` are never tapped (the final review
  found the first version took them: a "Call back" in the corner would have started a call). A control with a word
  that needs a person's OK (Buy, Send, Delete...) is refused `no_action`, naming it. A cut or empty read looks for no
  corner control (it used to fall back to the agent's older list, possibly of another screen): `back` swipes and says
  the screen's elements weren't read. A layer that is no sheet (a strip along the top) gets no touch: `no_action` in
  about the time of one read; a real sheet is tapped beside only on a point clear of anything that takes a touch.
  And when nothing qualifies, `back` gives up faster: one read when the picture didn't move across it (or, when that
  read was whole, when no fresh frame came after it: a bottom sheet of a slow app was read twice, 5.0 and 6.7 s, the
  second cut, which blocked its long reads for a minute), and no read after a way out that changed nothing on the
  stream. Cost: none on screens with a navigation bar.
- An `id` or `label` that an element and its own wrapper share is no longer `ambiguous`. `tap {"target": {"id":
  "closeButton"}}` in a shopping app answered `ambiguous` with `e3 other id=closeButton @16,81 40x40` and `e4 button
  id=closeButton @16,81 40x40`. Now matches that are one thing listed twice (frames alike within 2 pt, or one covering
  at least 90 % of the other) resolve to the one that takes the touch. Matches at different places stay `ambiguous`,
  and `index` still counts every match (so a recording of such a tap keeps `index: 1`). Cost: none.
- The note "this screen took about N s to read, longer than the usual time given" is said once per app: on the answer
  whose own read needed the long try after a cut normal read, with the time that read really took (to a tenth of a
  second), and again only after a long read of that app was cut and a later one read whole. It came on answer after
  answer, also for fast reads.
- The log watchers ask iOS's process list once for all of them. One watcher per app an agent ever opened each asked
  for the whole list (0.35 to 0.9 s a question over the tunnel), also with the phone idle: 73 questions in 30 s with
  about a dozen apps opened. Now one question serves every watcher, `logs` and `crash`: at most one a second while a
  watched app is in front and a client called in the last minute (or `logs` or `crash` were asked for), one every 30 s
  otherwise; a watcher of an app gone for a minute ends. What `logs` and `crash` promise is unchanged: each answer
  vouches only for the lines its question saw, and the same-life rule for pids holds. Cost: a `logs` call on a quiet
  phone asks at once; the window in which a reused pid could be mistaken grows from 3 s to 30 s while quiet.
- When the daemon's event loop is held for more than a second, the log now says by what: a watchdog thread writes the
  loop thread's Python stack once per stall (up to 15 lines of file, line and function names; no value, no source
  line, and these lines skip the accounts' scrub, which belongs to the loop's thread). The log had "the event loop was
  held for 15.63 s" during a look of a simple screen and nothing about the cause. `user_apps` (2.1 s seen just after
  it) now asks iOS for the six attributes it reads instead of every attribute of every app. Cost: one thread that
  looks four times a second.
- A touch near the top no longer goes onto a timer's banner. On a phone with iOS 26.5, a 23 s timer was started, a
  shopping app opened and looked at, and after the timer's banner came down, `tap {x: 200, y: 85}` went onto the
  banner and the timer's app came to the front. The banner check rests on the runner naming SpringBoard in front while
  a banner shows; asked every 0.5 s before and during this banner, the front route and activeAppInfo named the app the
  whole time. The runner's hit test does see it: SpringBoard's element framed `[11, 11, 408, 490]` at (200, 85), the
  app at (200, 150) and below, 13 to 32 ms a question; the status bar is SpringBoard's at all times (frames that end
  above 64 pt). Now, when the runner names the app the agent saw and a touch starts in the top 200 pt, the hit test is
  asked at that point:
  - a banner (SpringBoard's element there, not an icon and not its whole screen, reaching below the status bar; or a
    call's banner, `com.apple.InCallService`, whatever its frame) is waited out up to 8 s (asked again every 0.5 s),
    then `covered`;
  - the app itself, a web page's content (`com.apple.WebKit.*`: all of a page's top in a browser) and the keyboard are
    clear; any other process there (a game's overlay) can't be told: a point, an `o` ref or a picture text is refused,
    a touch aimed at an element goes;
  - a quick swipe from the banner up off the top edge (the `swipe` tool only, at least 40 pt long, at most 0.5 s: a
    shorter one is a tap on the banner, a slower one a long press) goes at once: that sent the timer's banner away
    without opening anything, and `covered`'s words now say so (a timer, an alarm or a call stays until answered);
  - in landscape the hit test is asked at the point mapped to portrait; while which side is up isn't known, a point in
    the zone is refused;
  - on the home screen the same question lets a point in the top 200 pt go when nothing of SpringBoard's is there (a
    pull from the top edge for Control Center, a widget), where every such point was refused; a point on SpringBoard's
    element there is refused as before; a touch aimed at an element of the agent's look goes when the hit finds that
    element (a Control Center module, a Notification Center row) and waits out anything else over it;
  - the picture-text aim's banner check asks the hit test too, at (the screen's middle, 80).
  The limit, measured: on an app that is slow to answer (a video feed whose reads time out) the hit test said "no
  element answered" at every point for about 3.5 s, and a pile of questions held the runner until it was restarted.
  So "no element answered" is an answer only at the screen's top edge (the portrait panel's, in landscape too); below
  it the question is asked once (no longer three times: see the banner check's entry below), and "no element answered"
  with nothing to tell the app from SpringBoard, or no answer within about 1.2 s, refuses a touch that starts in the
  top 200 pt, a point or an element alike, with its own words
  ("can't be told right now, because the app in front is slow to answer ...; try again in a moment, or aim lower"):
  the phone showed the hit test silent at a banner's own points over such an app. Such a silence never counts as a
  dropped line (no reconnect); never more than one hit question is out, the hit test that proves a touch's element
  included, and after one that got no answer none is asked for 5 s. Once a banner was seen at a touch's start, only an
  answer that nothing is over the point ends its wait: a silence keeps it waiting, then `covered`; that wait is 8 s for
  the touch in all, through the computer's touches too, and a pause, a lock or a person's touch ends it within a poll.
  The flick up goes on such an app too (on a banner it sends it away; with none it is the agent's own swipe of the
  app's top), and the slow words say so. A touch near the
  top of such an app can be refused though nothing is over it. Not asked
  (as before): a runner below route version 6 or without the route, `TAPWRIGHT_HIT_CHECK=0`. Cost: one hit question
  (about 20 ms) for each touch, points and elements alike, that starts in the top 200 pt of an app or the home screen
  the agent saw; none lower down.
- A touch aimed by a point, an `o` ref or a picture text in the top 200 pt is refused `covered` while the only word
  on the app in front is iOS's process list (the runner couldn't name it, and `open_app` had named that app). That
  list never has SpringBoard, so a notification over the app looks the same as the app alone: the touch that started
  the incident above could go out again on exactly the screens where the runner can't say (final review). A touch
  aimed at an element of the agent's last answer, or lower down, still goes.
- An answer whose read saw a notification come or go over the same app now says `Note: a notification passed over the
  app while this was read; look again.`, not that another app came to the front.
- The banner check asks the status bar first, then the touch's point once, and waits for a runner that is held. On an
  app whose accessibility is busy, every touch in the top 200 pt was refused "slow" (a promotion's close X at
  (383, 168) couldn't be tapped: the agent was stuck on the app's first screen), and on a hung video feed the check's
  own three questions at the app's point cost the connection. Measured: an ordinary notification banner sits below the
  status bar, which keeps answering as if nothing were there; and one question the app doesn't answer leaves the
  phone's runner waiting for it, 2.5 to 9.8 s, during which every hit question and the front route get nothing. Now,
  over an app held upright, the clock (66, 22) is asked first: a banner there (a timer's, a call's, or SpringBoard's
  whole screen while one comes or goes) holds every touch in the zone; "no element answered" there, slow (the runner
  held); SpringBoard's status bar there, then the touch's point, once: a real answer decides as before. A "no element
  answered" there is the app not answering only when the clock answered promptly (under 0.15 s: a link slow already
  can't vouch for anything; a late clock and a "nothing" at the point is slow) and the "nothing" took at least 0.2 s
  longer than the clock (the link's time is in both); the clock is then asked once more: when it says nothing too, as
  slowly, the runner is held, the app didn't answer where SpringBoard would have, and a touch by the computer's hands
  goes; when it answers, the point's "nothing" was SpringBoard's (a banner in motion): the touch waits a poll. A touch
  that would go through the phone's runner (no hands) is refused slow there instead: the runner is held, and its touch
  would land seconds late. A fast "no element answered" anywhere but the screen's top edge is a banner in motion: the
  touch waits a poll. SpringBoard's whole screen at the point over an app is a banner. In one check the app's point is
  asked once and the clock at most twice. Any "no element answered" that took 0.25 s or more marks the runner held,
  whatever the verdict (a hold missed costs the connection, one set by mistake one question). Known limit: while a
  banner comes or goes the clock too says a fast "nothing", so two answers delayed 0.2 s on the link after a prompt
  one, in that half second, could read as clear; it needs a fast "nothing" at a point below the status bar, not seen
  on the phone. After a question the app didn't answer (the
  banner check's, or the one that proves a touch on a view another process draws), the runner is known to be held:
  hit questions stop, the front route and tree reads wait (asking the clock every 0.7 s, 12 s at most) instead of
  stalling into a lost connection, so the answer after a touch on a hung app can take up to about 10 s; a touch by
  the hands waits for it with the hands let go, within its own 8 s, then is refused with the slow words. A banner wait
  stays within its 8 s for the touch (and one poll), asking the clock once a poll while the runner is held. The read's
  banner note asks nothing after a read that was cut short (its question to a busy app held the runner: a tap by text
  took 8.5 s). Landscape, the
  home screen and a point inside the status bar ask the touch's point once. A home-button phone has no status bar at
  the clock: the app answers there (or, busy, says nothing and the touch is refused slow), and the point is asked once.
  The window between the check and the touch is wider on a busy app: about 0.65 s between the point's answer and the
  touch (the point's 0.3 s wait and the confirm's), up to about 1.65 s after a banner wait (the wait's clear is taken
  for 1 s): made small, not closed.
- A tap that worked is no longer answered "No visible change." because the app was slow to show it. In a read-only
  sweep of a React Native app, two taps on buttons were answered "No visible change." after 0.38 s, and the look right
  after showed the next screen: the app had started its navigation a few hundred ms later. Since 2.0 a tap takes about
  0.1 s (3 s in 1.10, which hid this), and the settle believed an unchanged screen after about 0.3 s (0.8 s after a
  touch from the computer). The note then said "try once more", so the next tap would have landed on the new screen.
  Now a tap, long press or toggle aimed at an element that has an action (by ref, id, label or text) is answered
  "No visible change." only once 1.5 s have passed since the touch with nothing changed; a change that starts within
  them settles as before, and the answer shows the new screen. The same holds for the settle a `look: false` touch
  leaves to the next call. The note now says what was waited and that a look or a `wait_for` comes next: "nothing on
  screen changed within 1.5 s. The app may still be on its way: look, or wait_for what you expect, next; only if the
  screen is still the same, try the touch again, ...". A point, an `o` ref, a picture text, an element with no action,
  a scroll, a swipe or a drag keep their times, and so does an app whose screen never stands still (its 0.5 s cap).
  What it costs: a touch on a button that does nothing now answers in about 1.5 s instead of 0.3 s (0.9 s with a touch
  from the computer); a touch whose screen changes costs nothing more.
- Touches and the front record, tightened (CodeRabbit's second review of 2.0.3): a touch aimed at an element of the
  agent's list in the top 200 pt is refused `covered` when the hit test finds another app's sheet over the whole screen
  there, as a point is; an element of a list read with the system over the app (an alert's button, a Control Center
  tile) is refused `stale` once the app is alone in front again (its place is the app's now); a fast touch the runner
  refuses before playing it is checked again before it is played another way. `open_app` and `open_url` read what is in
  front inside their own action, right after the open, so another agent's call can't come in before the record;
  `open_app` records it only when it is the app it opened, else the next touch is refused `unknown_front`; a front record whose read fails leaves none (`no_look`), never the app before. A `run` step's
  `expect` credits the app whose read found its text, id or label (a picture check read in another app makes it
  unknown), and an `open_url` step's link `expect` records its app as other steps' do (its next touch was refused
  `stale`). `type_text` without a target reads its field with a real normal-budget read (it could get the short budget,
  or no read at all, and type into whatever had focus). `back` reads again when a picture that came during its read
  shows the sheet moved. The 1.5 s in which "No visible change." isn't believed after an element touch counts from the
  touch, not from the call's start (a banner wait before the touch used it up).

## 2.0.2

- A touch connection that is acknowledged and reaches nothing is caught in more cases. A start of the service can
  open a touch connection (CoreDevice HID) that the phone acknowledges and that does nothing: every tap answers "No
  visible change". 2.0 opens such a connection again after three taps on elements that changed nothing, but only
  while no gesture had changed the screen, and a scroll or a swipe on a screen that changed by itself counted as one:
  the connection was then trusted for as long as the service ran. Now:
  - only a tap, long press or toggle aimed at an element or at a text of the picture counts, for the connection or
    against it, and only when the screen showed the outcome for certain (it changed and then stood still, or stood
    unchanged; a wait that ended on its cap or on a stall says nothing);
  - a connection that had landed touches is doubted the same way: three such touches in a row that change nothing
    open it again (the same button pressed again and again counts once). That costs the opening and those touches;
  - when the new connection changes nothing either, touches go through the runner for 10 minutes instead of for
    good, then the hands are tried again; each time on the runner is twice the one before, up to 6 hours.
  The answer says so each time. Not caught: a connection that reaches nothing on a screen that never stands still (a
  video feed), where no touch shows its outcome for certain.

## 2.0.1

- A screen that another process draws inside an app lists its elements again: an in-app browser sign-in sheet
  (`ASWebAuthenticationSession`, `SFSafariViewController`) read as "0 elements" in 2.0.0, where 1.10 listed its fields
  and buttons. 2.0.0 made every screen read the runner's direct read, which asks the app's own process only. An ordinary
  read is XCTest's own snapshot again, as in 1.10; the direct read stays for an app whose screen didn't answer in time.
  The touch itself stays as fast as in 2.0.0; a look, and the read that follows an action, take about as long as in
  1.10 again (measured: Settings > General 0.94 s against 0.54 s, the home screen 0.42 s against 0.21 s).
  `TAPWRIGHT_TREE_PATH=lean` reads the 2.0.0 way.
- A tap or long press aimed by `{text}` that no element carries looks for the text in the picture on a screen that was
  read whole as well (a canvas, a web view that exposes nothing, a picture with words), not only on one whose elements
  weren't read: a look had listed the text as an `o` ref and `tap {text}` answered `not_found`. There it matches only
  what a look lists as `o` refs: text no element carries, above the keyboard (never a key or a word suggestion, so a
  return key that reads "Send" is not pressed), and not for a step of a replayed script. With the keyboard up the
  touch goes where the text was read and the keyboard is not closed first (closing it can move the form). A
  `not_found` of such a tap now costs one read of the picture's text.
- A touch aimed by a `{text}` found in the picture never takes a notification banner's own words for the app's, and
  waits a banner out as a touch aimed at an element does (on a screen whose elements weren't read too).
- `type_text` into a field that takes the keyboard's focus a moment after the tap (a field of an in-app browser sheet)
  waits for it, up to 1.5 s as for any field. It answered `internal: the phone side failed: WebDriverAgent: no such
  element`: the runner says "nothing has the focus yet" as an error, and the first question came before the focus did.
  A field that never takes it is refused in words (`not_actionable: ... didn't take focus`), and `type_text` with no
  target and nothing focused says the old text may remain instead of failing.

## 2.0.0 (2026-11-26)

- Faster over USB: Tapwright's requests to the runner on the phone and the live screen stream now go straight through
  the cable's own channel (usbmuxd) instead of through the developer tunnel: a status check answers in 1 ms, a screenshot
  in about 240 ms instead of 400 ms. The tunnel stays for starting the runner and for what needs it, and carries
  everything on Wi-Fi, or over USB when `TAPWRIGHT_DIRECT=0` is set.
- Hands: taps, long presses, swipes, scrolls and drags go from the computer straight to the phone's touchscreen through
  CoreDevice HID, on the connection Tapwright already has. No XCTest touch synthesis: a tap is played in about 50 ms
  instead of about 300, works while an app plays video, and in landscape too. Free swipes move as a finger does (a short
  rest, an eased start and end, a slight curve); scrolls keep their shape, so a list still stops where the finger does.
  `TAPWRIGHT_HUMAN=0` keeps straight swipes. Where HID can't be used (iOS older than 18, iOS 27 until the display stream
  lands, or `TAPWRIGHT_HANDS=runner`), touches go through the runner as before; `TAPWRIGHT_HANDS_LANDSCAPE=0` leaves
  landscape to the runner.
- A touch that may have been sent is never sent a second time another way: if the link to the phone drops in the middle
  of a gesture, the call answers that the touch may have been played (look first), and for 5 seconds after a release
  that could not be sent nothing is touched through the runner either.
- After a touch from the computer, `No visible change.` is only said 0.8 s after the touch ended (the phone answers a
  touch at once, and a page may still be opening), and a settle can't end on a row's highlight (not before 0.35 s).
- `press_button lock` locks the phone (the runner can't); `home` and the volume buttons are pressed through HID too.
- `pinch`: two fingers spread (`scale` above 1, zoom in) or pinched (below 1, zoom out) about a point. Needs HID.
- Needs pymobiledevice3 11.63 or later.
- The runner is now at route version 15 (`tw-16.15.3.15`). A phone with an older runner keeps working (without the
  new reads, as in 1.10.0); to install the new one, run `tapwright doctor --fix` (phone on USB, `tapwright serve`
  stopped: it signs the runner again with your stored profile and installs it) or `tapwright setup --force`.
- Screens that never answer accessibility reads in time (TikTok's For You feed, games, canvases, some web views) no
  longer stop Tapwright. With the new runner every read is bounded: a tree read answers within its budget (3 s;
  `TAPWRIGHT_TREE_BUDGET` in ms) with what it could read, and every other accessibility read stops after 3 s
  (`TAPWRIGHT_AX_TIMEOUT`, in seconds). An app whose read was cut short gets a 1.5 s budget for the next 60 s, so a look
  there doesn't cost 3 s each time; once it answers whole again after more than 1.5 s, the normal budget comes back.
  A screen that stands still (a profile, a photo post, a paused video) gets the normal budget once, then the memory
  holds for its 60 s too, so a still screen that doesn't answer doesn't pay the normal budget on every read.
- A screen that doesn't answer and keeps moving (a playing feed) is not read again for 8 seconds after a real read: the
  app in front is asked for instead (it takes a few milliseconds), so an action there doesn't pay a read before and
  after it. One real short read goes out every 8 seconds.
- A look at such a screen still answers: its header says `Elements: none (the screen's elements weren't read within
  the time given)` or `Elements: partly read`, lists what it could read, and the text in the picture follows as `o1`, `o2`…
  refs without asking (`ocr: false` leaves it out), with the picture.
- Text from the picture is read on the phone by Apple's Vision when the runner has it (faster than this computer's CPU),
  also for `look {ocr: true}`; RapidOCR on this computer (`pip install "tapwright[ocr]"`) is the fallback, and a failed
  read on the phone falls back to it instead of failing the look. `TAPWRIGHT_RUNNER_OCR=0` reads only on this computer;
  `TAPWRIGHT_OCR_LANGUAGES` (e.g. `en-US,ar-SA`) sets the languages the phone reads.
- Actions on such a screen work: a tap or long press at `{x, y}`, an `o` ref or a `{text}`, `swipe`, `scroll` (by
  direction, or at a point), `press_button`, and `type_text` without a target (into whatever has the keyboard's focus; it
  isn't cleared first, a saved account's value isn't typed there, and a recording keeps no text typed there, as for a
  password field). The answer says what was done and `Elements: none…`, with the picture after it unless
  `screenshot: false`.
- A tap or long press aimed by `{text}` on a screen whose elements weren't read looks for the text in the text read from
  the picture and touches the centre of the line that shows it, as `wait_for` does. Several lines show it: `ambiguous`,
  listing them as `o` refs of a new reading, or pick one with `index`. When the phone was used between the reading
  of the text and the touch (a person in the live view, another agent), the touch is refused `stale`: look again. The
  same holds for a touch on an `o` ref, and an action of your own that may have sent input ends your `o` refs. A
  target by id, label or `e` ref there, a
  `{text}` the picture doesn't show, and a `{text}` target of any other call than `tap` and `long_press` (`toggle`,
  `type_text` into a named field, `scroll` to a target) answer `not_found` with how to reach the screen. `wait_for` a
  text also looks for it in the picture's text there; an id or label there can't be checked, so `wait_for`, `expect`
  and a `run` step's `if` answer `timeout` saying so (never `Done`, never a failed check; the run stops there).
- On such a screen nothing is reported as known that wasn't read: `audit` and `ux_check` answer `unsupported` (a
  report from part of a screen would be false), no place, road or route is saved from it, `explore` files no "no way
  back" from it, a journey's stress says survival couldn't be checked, `compare_screen` won't ignore elements it
  couldn't read, and a replay stopped there is no failed route and no break to repair. `notifications` says when
  Notification Center was read only in part.
- With the runner at route version 10 or later, a tree read with a budget is the runner's lean direct read (the
  attributes the list uses): faster than XCTest's way on every screen measured, and it keeps to its budget on a screen
  that never answers (`TAPWRIGHT_TREE_PATH=direct|xctest` forces one way; `TAPWRIGHT_TREE_ATTRS=std` turns the lean set
  off). With route version 9 the normal budget reads the way XCTest does and the short budget the direct way. (2.0.1
  changed this: see above.) Touches by
  point or `o` ref there aren't refused as `stale` for a picture that keeps moving.
- Actions on a screen that doesn't answer settle quickly: the answer waits at most 0.5 s for the picture to stand still
  (instead of 2 s), 1 s while that app's tree reads whole, and 2 s after the app was launched, until the screen stands
  still or reads whole again.
- The look after an action, `back` and the pictures are quicker with runner route version 11: the app in front is found
  without reading it (`/wda/tw/front`), the picture comes from the runner as a JPEG in about 50 ms (the PNG took
  250 to 640 ms), and a cut-short look gets its picture and its text in one request. `back` takes its button from your
  last list, without a new read, when that list is the newest, whole, current and the screen stands still.
- A read the runner gave up at once (an app just launched) is asked again within its budget, so a launched app is not
  taken for one that doesn't answer. A new session reads the screen's size without reading the app in front, so a screen
  that never answers no longer holds up the connection. `not_answering` is now only for an app that blocks even these
  bounded reads.
- `open_app`, `close_app` and a crash check use a kept list of the installed apps (asking the phone takes about a
  second): it is given at once, read again behind the call when it is old, and asked fresh for a name it lacks. The
  `apps` tool itself always asks the phone. `close_app`
  answers without waiting for the runner to stop the app (an `open_app` waits for it), and the call after your own
  `close_app` looks for no crash of the app you closed. Measured on a phone: `open_app` 3.3 s to 1.4 s, `close_app`
  2.7 s to 0.5 s.
- `TAPWRIGHT_TRACE=1` (for `tapwright serve`) also times the calls to the phone's own services.
- After an action with `look: false`, the next call waits for what that action started before it reads the screen
  (Settings shows nothing for about half a second after a tap on a row, then pushes the page: the next call took
  that pause for the end and read the page being left). A change only at the screen's edges (the scroll indicator
  fading, the home indicator) no longer counts as a change. A swipe of 10 points or more reads nothing before its
  drag. `back` takes its
  button from your list when the list was read a moment ago.
- The touch connection is opened when the phone connects, not on the first touch. If touches are acknowledged by
  the phone but none has changed the screen since the connection was opened (3 taps on elements in a row), it is
  opened again, and
  if that doesn't help touches go through the runner; the answer says so each time.
- `press_button lock` answers `Locked the phone.` and the daemon knows at once: a touch right after it is refused
  `locked` (before, it learned of the lock up to 5 s later).
- A tap, long press or `back` aimed at an element in the top of the screen waits for a notification banner to leave
  (with runner route version 11 or later): a banner that slid over the element used to take the touch and open its
  own app. A point you give as `{x, y}` is touched as it is.
- Text read from the picture in landscape is right again: with the screen turned, Apple's text reader returned each
  line upside down (`789` as `68L`). The runner now reads a turned screen both ways up and keeps the better reading.
- Over Wi-Fi, a read whose answer never comes is asked again after its budget and 5 s (10 s before).
- A widget is never the app in front. With an interactive widget on the home screen (a Smart Stack that turned to
  one), WebDriverAgent and iOS's own process list both named the process that draws widgets as the app in front:
  the home screen read as a screen with no elements, each read cost its whole budget, and `notifications` could
  not close Notification Center. The runner (route version 15) and the daemon now name the home screen.
- Measured on one phone (iPhone 14 Pro Max, iOS 26.5, USB, Settings app, 1.10.0 and 2.0.0 one after the other,
  medians): `open_app` 4.6 s to 1.7 s; `look` 0.53 s to 0.28 s; a tap with `look: false` 0.28 s to 0.11 s; a swipe
  3.6 s to 1.3 s; `close_app` 2.7 s to 0.55 s; `press_button home` 1.7 s to 1.2 s; a tap by label that opens a page,
  with its answer, 3.3 s to 2.4 s; `back` 4.0 s to 3.4 s; a scroll 1.5-1.9 s, unchanged. What is left in a tap's
  answer is the phone's own: about 1.2 s until the page stands still and up to 0.9 s for iOS to hand over that
  page's elements. On TikTok's For You feed, which 1.10.0 could not drive at all: a look 0.1-0.8 s, a swipe 0.9 s,
  a tap 0.6 s.
- MCP: an action's `screenshot` and look's `ocr` are unset by default (the daemon decides, as above); `false` still
  turns them off. `--lazy-tools` and `--no-hints` list 1.8.5's tools as before (without `pinch` and `press_button lock`;
  the daemon takes both from any caller).

## 1.10.0 (2026-11-21), "the Always-On Update"

Plug and forget: a phone that stays plugged in needs a person only after it restarts. iOS asks for the passcode ("Enter
iPhone Passcode for XCTest") only when a new test runner starts, and only once its last consent is about 8 hours old; a
runner that keeps running is never asked (serve.log, 11-13 to 11-19). So Tapwright now keeps its runner.

- `tapwright service install [serve's flags]`: a Windows logon task (hidden, normal priority, no time limit, least
  privilege) runs `tapwright serve --keep-alive` with the flags given, `--accounts` included as an absolute path (the
  passcode stays in the vault file). Flags serve would refuse are refused at install (two of `--apps`, `--dedicated`,
  `--phone`; a missing vault or policy file; a `%` in a value). `service install` waits up to 30 s for the daemon to
  answer, and says "still starting" past that. `service status` says whether the task is there, whether the daemon
  runs, and when it runs without the service's `--keep-alive` or vault. `service uninstall` removes the task (and the
  empty `\Tapwright` task folder). On macOS and Linux it prints the launchd agent (started again only after a failure)
  or the systemd user unit to add, and saves nothing.
- On Windows the flags are saved in `~/.tapwright/service.json`, and until `service uninstall` every daemon started
  automatically (an agent's call after `serve --stop`, or before the logon task ran) uses them, checked again at each
  start: when they can't be used any more (a vault or policy file moved), serve.log says so in one line, a plain
  `serve` starts, and `service status` says why. A scheduled run's own vault is kept when the service has none.
- The daemon no longer stops after 30 minutes unused while a phone has been there within those 30 minutes (live, locked,
  or waiting at a lock or the passcode prompt); a short USB drop doesn't stop it, and a phone that stays away does.
- The passcode unlock: an attempt that unlocks the phone is no longer counted. The limits (2 an hour, 3 a day) apply
  only to attempts that may not have unlocked it; the stop after a refused passcode and `tapwright unlock-reset` are
  unchanged. Attempts recorded by 1.9.0 (successes included) still count for up to a day after the upgrade. More than
  10 unlocks in an hour are noted in serve.log (a phone that keeps locking).
- A reconnect keeps the running runner when only a request timed out: a new session is asked for once more on the same
  runner (its `/status` asked up to 3 times, once per reconnect) before the connection is rebuilt and the runner
  replaced, as before. The log says whether the runner was kept or replaced.
- No runner is started on a phone that restarted and hasn't been unlocked since, when it also says its passcode is
  needed (CoreDevice's lock state, read without WebDriverAgent, the whole read capped at 5 s): calls answer `locked`,
  "unlock it once with its passcode". `serve --restart-gate off` (which `service install` carries) or
  `TAPWRIGHT_RESTART_GATE=0` turns this off. With `TAPWRIGHT_LOCK_GATE=1`, no runner is started either on a locked
  phone whose consent is older than 7.5 h, so the prompt comes up when a person unlocks it. A start that went on after
  the prompt records when (`~/.tapwright/automation.json`).
- The passcode unlock types only on the lock screen's own passcode view: every key it types on, and the passcode field
  when it uses one, must lie inside the cover sheet's window in the raw tree (in any language, and whether or not that
  window or another one is listed). On top of that, any other listed window, a "Remind Me Later" button or the update
  screen's title ("Enter Passcode to Update ...") refuses it (`locked`, asking the user to close that screen; nothing
  is typed). iOS's "Enter Passcode to Update Tonight" is such a screen, and the passcode typed there schedules an iOS
  update. The words of notifications and Live Activities ("Order update") never refuse. The screen is read again right
  before the first key, and the keys typed are where that last read found them.
- The `unlock` tool's description says the new rules with hints on; `--no-hints` keeps 1.8.5's words.

## 1.9.1 (2026-11-20)

- The phone reconnects over USB again after it drops off USB and comes back. Once Tapwright had reached the phone
  over the network, 1.9.0 failed every later USB connect with "couldn't open the developer tunnel over USB: 'tuple'
  object has no attribute 'service'" (pymobiledevice3 11.57 and later), or quietly reused the old network connection
  instead of USB (11.50 to 11.56).
- Reaching the phone over the network (`--host`, or the same Wi-Fi) now works with pymobiledevice3 11.57 and later.
  It failed there in 1.8.5 and 1.9.0.

## 1.9.0 (2026-11-19), "the Token Update"

Fewer calls per task (AGENT-TOOLS 1.17 §30). Nothing is taken away: every 1.8.5 call, argument and answer still
works, and `--no-hints` gives 1.8.5's behaviour back.

- Routes save themselves: the way a session went from the app's start to a screen (taps, back, open_url and the scrolls
  before them) is kept as that screen's route in the app's map folder (`"auto": true`), with no `record` call, and
  `drive {"route": "<name>"}` replays it in one call. A route is named by the name given with `map {"name"}`, else by
  the id of the move that reaches the place, else `place_<n>`: never by a label or a title. Navigation only: any typing
  (in a `run` too), a toggle, a tap that stays, a touch the policy held, and a tap that leaves a form by a control that
  may submit it break the way from there; only a route the tool saved itself carries it on after a drive, a person's
  route never. One
  route per place: a shorter way replaces it, one whose own steps fail twice is dropped (not reaching its start never
  counts; an end read while the screen was still coming in is judged on the same screen by its own ids, and set to
  where it settles), and at most 50 per app. A person's route is never replaced. The keyboard's own ids are never part
  of a place.
- The first answer of a session that shows an app says what it can reach in one call with nothing to give, the most
  used first, else the most recently reached: `Known: plan_trip, dest_card_kyoto (one call each: drive {"route":
  "<name>"})`. Only routes that are strictly navigation are offered (no nested drive, typing, vault value, floor word
  or link value such as `[id]`); a person's route that does more stays drivable by name. A name the redaction would
  change is left out; none in a user's-eyes journey.
- The MCP instructions begin with the shared token rules: known steps in one `run` with an `expect`, target by id, a
  screenshot only to judge looks (`screenshot: false` on a `look` that only reads), use `Known:`, hand a long task's
  driving to one small agent, a bug report is `bug_report`.
- `Hint:` lines in the shared words, at most one per answer and each once per session (a daemon restart starts the
  session again), none on a safety refusal or a pause, in the order logs > known way > form > screenshot > long task: the
  app's own logged error or a crash since `logs` was last read (never a tool error), three taps along a known way, a
  form opened (2 or more inputs and a button), a screenshot the text already covered, a long task (from the 20th call,
  worded so a helper agent carries on).
- A touch whose target the keyboard covers presses a Done when a touch outside and a drag don't close it (Wayfare's
  trip form, whose last field is multiline), only ever a button named exactly Done, under two rules: the keyboard's own
  input accessory Done (in the keyboard's window, its bar on the keys' edge) for any covered target; the keyboard's Done
  key only for a `tap` on a submit button the floor doesn't hold (Save trip after Notes) while the focused field is
  multiline and holds a readable value. Never return, Go, Send, Search, Next or Join. A line break the Done key adds at
  the end is taken back with one backspace while the keyboard is still up and the field focused; if the keyboard closed
  with it, or the value changed otherwise, it is left alone; the answer says either. If the screen changed after the
  Done key closed the keyboard (it may have submitted the form), the call is refused `stale` and the tap never goes
  through. The dismiss key is still tried; if nothing closes the keyboard the tap is refused as in 1.8.5, with a hint
  that Return can submit.
- `--no-hints` (on `tapwright mcp`, `serve` and `call`, or `TAPWRIGHT_NO_HINTS=1`): no `Known:` or `Hint:` lines, no
  route saved by itself and none shown, no Done press; `mcp --no-hints` also gives 1.8.5's instructions.
- Tests keep the tool's home in a folder of their own: a daemon test no longer writes maps or reports to
  `~/.tapwright`.

Round 2 (from the 21-run benchmark of 1.9.0, AGENT-TOOLS §30.1a, §30.4a):
- The core tools load with the session: `open_app`, `open_url`, `look`, `tap`, `type_text`, `run`, `scroll`, `back`,
  `toggle`, `wait_for` and `drive` carry `_meta {"anthropic/alwaysLoad": true}`, so Claude Code lists them without a
  ToolSearch turn first; the others stay deferred. The listed schemas lose pydantic's `title` keys. `tapwright mcp
  --lazy-tools` (or `TAPWRIGHT_LAZY_TOOLS=1`, or `--no-hints`) lists 1.8.5's tools byte for byte, all deferred.
- The keyboard is told, not fought: `Keyboard: shown (covers trip-save; a tap on it tries to close the keyboard first)`
  (`presses the keyboard's Done first` when its accessory bar has one); a keyboard that stays up over a touch it doesn't
  cover is said plainly in its own note (`the keyboard stayed up ...; it doesn't cover this target, so the tap went
  ahead.`), beside the usual "report it as a finding" note when the touch changed nothing.
- Route memory that gets used: the way begins at the session's first screen (an `open_url`, a first `look` or action),
  not only after `open_app`; a search's result is kept as "scroll to it, tap it" by its id when a read of the screen
  from before the typing held it, and the tap on it comes right after the search (never the typed text; such a route is
  dropped after one failed replay; a search typed as the session's first call, or followed by any other call, keeps
  nothing; "search" is a word of the field's id, label or placeholder, not a part of "research"); routes are kept per target, not
  per place (a way via Lisbon no longer replaces one via Kyoto); each `Known:` name shows its way in ids,
  `dest_card_lisbon (scroll to dest-card-lisbon, tap)`; and `map`'s listing ends with the `Known:` line too.
- In `run`: `expect {"id": X, "text": T}` (that element shows that text) and `optional: true` on a `wait_for` (skipped
  when nothing comes) are taken instead of refused; an `open_url` step's `expect` says when it waited out the app's
  loading screen (within its own timeout, ending the moment it holds; the tool never opens a link again).
- `look {"ocr": true}` without OCR installed answers the look with a note on how to install it; `bug_report`'s answer
  carries the report's "What happened" line and its steps' count and says nothing more needs reading.
- The form hint fires on 1 or more inputs and a submit-worded button (Save, Submit, Continue...), besides 2 or more
  inputs and a button. This is Tapwright's own reading of AGENT-TOOLS 1.17 §30.3's "2 or more inputs" (which never
  fired on Wayfare's trip form, one field and steppers), made while Tapline is paused. A screen with a search field
  gets no form hint.
- The instructions under the shared token rules lose Tapwright's 1.7.5-era lines (options that no longer restrict
  anything), say a doubled line once, and add "Start with open_app (or a look at the app in front)"; the shared block is
  unchanged. `logs` shows the app's own lines and counts a system framework's, saying how many are errors (`all: true`
  shows every line).
- `--no-hints` keeps giving 1.8.5's behaviour for all of these, with two exceptions that make nothing harder:
  `expect {"id", "text"}` and `optional` on a `wait_for` are taken there too (1.8.5 refused them `bad_params`).

## 1.8.5 (2026-11-19), "the Bug Report"

- New tool `bug_report` (and `tapwright bug`): one page for whoever fixes a bug, readable in a minute and holding nothing
  private (AGENT-TOOLS 1.16.2 §29). A folder per bug under `~/.tapwright/bugs/<app id>/<bug id>/` with `report.md`,
  `report.html` (the same page, one file, no script, every text escaped), `repro.json` (the finding's script, `${typed}`
  for any typed value), `finding.json` (the finding with its `bug` record) and, only when allowed, `picture.jpg`. The page:
  title, what happened, how to see it (steps written for a person, the last 15), reproduced, environment, where (the place
  and its key's signature, the top 8 native frames with the app's own marked `*`, addresses and offsets dropped, and a
  system sheet that was in front by its kind only), logs (20 lines at most), picture, seen before.
- Three sources: a finding of an explore report (`finding`, `run` defaulting to the newest report of the app in front),
  this session's last `run` or `replay` that stopped `expect_failed` (`from: "failure"`), and what you saw while driving
  (`from: "now"` with a one-line `note` and `expected`: the last 10 touches of the app become the steps; a touch that
  can't be named, such as a person's in the live view, starts the path after it; `unsupported` with `serve --no-log`).
  `bug` shows a kept bug again, and `with_picture: true` adds its private picture while its source file still exists.
- One bug, many sightings: the signature is the first 16 hex of a SHA-256 over the kind, the place's KEY (never its name:
  a place is `place_<n>` until named, and an explore report now keeps each finding's place key, so a renamed place keeps
  its bug), the first line of `got` with numbers, times, dates, hex and UUIDs as `#`, and for a crash its exception type
  and top app frame's symbol. The same signature again adds to `seen` (count once per source, last time, builds) and
  rewrites only the page's `Seen before` line. A finding with no place key is never merged. The newest 100 bugs of an app
  are kept. `tapwright bug list [--app ID]` lists them.
- Redaction at every sink (§29.6): one single-pass redactor over every vault value in every form, the one-time codes and
  every value typed in this session (registered before it is typed; the explorer's public fake values are not), applied
  before any cut, to the page, both files, the script, the finding, the title, the answer and the CLI. Paths are cut to
  file names (no user folder). Before anything is written every text file is grepped for every form of every value and
  every 12-character piece of each; a hit writes nothing and names the file, never the value. A redactor that fails hides
  the text. A run folder is read only inside the explore home, and each file it names only inside it.
- The reproduction check (§29.4): `verify` (1 to 10 runs, `true` for 3; by default 3 for a finding or a failed check)
  relaunches the app (its data kept), drives to the script's start over the map and runs `repro.json`, counting the runs
  that end with the same signature: `3 of 3 runs`, `1 of 3 runs (flaky)`, or `0 of 3 runs: not reproduced`, which keeps
  the bug. Every move is the agent's own call through the ONE dispatch gate of 1.8.0 (the skip floor, judged on the
  element the touch really goes to after resolution and scroll), with nobody asked: a typed step or a step whose target
  holds a floor or policy word stops the check before anything is touched (`not checked (step 3 needs a person (a typed
  value))`), and a word only the actual recipient holds stops it at dispatch with no move of that step. A person, Pause
  or a locked phone stops it (`stopped (busy)`); no explore starts while it runs. A check that can't run never stops the
  bug from being made: the page says why (`no reset reached a known place`, `an unreachable place has no steps`, `reset
  "app"` that Tapwright has no `app_command` for, `no phone connected`). A later check replaces the `Reproduced` line and
  the reset line. `tapwright bug verify <bug id> [--verify N]` and `tapwright bug <folder> <finding> --verify N` check
  through the daemon; exit 1 when it didn't reproduce, 2 when a person or a refusal stopped it.
- Export (§29.7), only when your user asked: `{"to": "zip"}` writes `<bug id>.zip` next to the folder, with no network, a
  fixed time and no user name or path; `{"to": "issue", "repo": "owner/name", "confirm": true}` opens a GitHub issue with
  the user's own `gh` (title the page's, body `report.md`), and commits `repro.json` (and the picture when it may go) to
  `qa-reports` under `.tapwright/bugs/<app folder>/<bug id>/`, so two apps' bugs with one id never share files. Without
  `confirm`: `not_allowed: needs_confirmation`; a public repository, or one whose visibility can't be read, needs `public:
  true`. A private picture goes only with the export's own `with_picture: true`. Every text sent is grepped again with the
  live values and the export is refused if any is found (`export refused: a vault value was found in report.md.`, never
  the value), nothing sent. A new audit kind `export`: one line per export, a refused one too, its detail the target and
  the bug id, never content; with no audit line nothing is sent. An export that fails after its line was written (a
  zip that can't be written, an issue `gh` refuses) adds a second line with that outcome. `tapwright bug export <bug id> --to zip|issue [--repo
  owner/name] [--public] [--with-picture] [--yes] [--app ID]` asks `Send to GitHub? [y/N]` (`--yes` without a terminal).
- Privacy (review R185): a link is kept only as the pattern of a place's link it matched, never its query, fragment or a
  token in it (one that matches none starts the path after it); a row of a list with no id is `the 1st row of the list`,
  never its text; paths are cut in `got`, `expected` and the note too (`file://` URLs and UNC paths as well, a path ending
  at a user folder is `~`). A bug of an app that isn't one of the daemon's test apps (`serve --apps`) keeps no screen text
  and no log lines beyond its own normalized `got`, its picture is private, and any export of it, a zip too, needs
  `confirm`; its page says why. An explore finding records the system sheet that was in front (`system`), and a picture
  taken with one in front is private for any app. The issue's body escapes `@` and `#`, so it mentions nobody.
- Safety of the folder: changes are made under one lock per app (shared with the command line); a check reads the bug again
  before it writes, so a sighting made meanwhile is kept and a removed bug isn't made again; retention never removes a bug a
  check holds; an update re-reads the kept bug through the redactor, so a value added to the vault since is hidden. A failed
  run's steps are kept as replayed (their arguments and `expect`), so its check can reproduce it. While a daemon runs, the
  command line's make and export go through it (its live values); without one, GitHub needs `--accounts` and the answer
  says which values were checked.

- Phone checks (W177): `verify` works on a development build. After the relaunch the check waits (up to 30 s) until the
  app's screen is no loading screen (`Loading from Metro…`, `Downloading n%`, a spinner, a blank screen), then drives to
  the start, and tries the way once more when the screen isn't the start (a link opened while the app was loading was
  lost, so every run was `not checked (no reset reached a known place)`); a check that met the deadline says `the app was
  still loading after 30 s`. `explore` waits the same way before its first read and after each relaunch (started on the
  loading screen it answered `0 places, frontier empty`).
- `bug_report from: "failure"` finds the failure a thin `tapwright call run` left: each thin call is a process with a client
  of its own (its parent process), so the run and the report were two clients. A thin call now also takes the last failed
  check a thin call left; a failure that can't be kept is said in serve.log instead of being swallowed. A thin call's
  first touch also knows the place the last thin read left, so `from: "now"` pages start `Start on <place>.`
- Explore reports no longer keep typed field values: an element line of a text field (an accessibility or usability issue
  quoting `id=bug-note value="…"`) shows `value=<field value>` in `report.md`, `report.json` and every bug file.
- Pages: an accessibility or usability bug's title is its rule and target (`Contrast: id bug-note`); `from: "now"` logs
  are the app's own lines (no XCTest or system framework lines), the same link opened twice in a row is one step, and a
  bug no check was asked for says `Reproduced: not checked.`. The count of a bug is of sightings (two explore runs: count
  2), with how often they saw it in all kept as `seen.occurrences`.
- The phone's lock is seen again: the runner (`tw-16.15.3.8`, version 8; `tapwright setup --force` installs it) reads the
  lock state from iOS on every check. It kept a flag only iOS's change notices set, so a locked phone could read as not
  locked (the owner's lock went unseen and `unlock` answered "The phone isn't locked."), and an unlocked one with
  Notification Center open as locked.
- `unlock` finds iOS 26's passcode keypad (seen on a Face ID iPhone with iOS 26.5, where it answered that the
  passcode entry couldn't be found): the keypad is on the screen but under a view whose frame lies outside it, so
  the tree listed every key as off the screen. Such a keypad (each digit's key once, every key's centre on the screen,
  every other check as before) is used only after the runner's hit test confirms that touches at four keys (always 1,
  3, 5 and 0, whatever the passcode is) land on those keys in SpringBoard; iOS 26 answers each key's round face,
  unnamed, inside the key. Without the hit test (an older runner, the check off, landscape) or the screen's size, the
  answer is `not_proven`.

- A bug made `from: "failure"` names the place the run's answer named (a thin run's own read; it said "an unnamed
  screen"), and its Logs are the app's own lines, as `from: "now"` keeps them, not the run's log block with iOS's lines.

- Review (PR #21, CodeRabbit): the bugs folder's lock is a pid lock: a holder that is slow for minutes keeps it (it was
  taken over after 60 s), and only its holder releases it. A rewrite of a bug (a check's result, a sighting, a picture) is
  staged whole and swapped in, so its files are always of one version, and a failed write leaves the old one whole; an
  export reads the bug once, under the lock, so the picture and whether it may go come from that one version. A check's
  result is never written into a bug removed and made again meanwhile, each check holds the bug on its own (a second check
  that stops at once no longer ends the first one's hold), and an update whose `repro.json` can't be read again writes
  nothing. A bug is read only inside the bugs folder (an app folder that is a link is never followed).
- `serve --phone` no longer makes every app a test app for bug reports: only `--apps` (or `--dedicated`) names them, so
  another app's bug stays private and its export needs `confirm`.
- A check's run starts from a fresh process (a refused `close_app` makes no run), counts nothing that shows after its 60 s,
  reads a dead end's place and its back button from one screen read, and refuses a script with a step that isn't one
  rather than running a shorter path. A bug check reads the caller's `--policy` words, as explore does.
- Export: each zip has its own staging file (two exports of one bug no longer move each other's bytes into place); a file
  that can't be read or a zip that can't be written is a plain refusal; an issue that failed after its files were committed
  says so, names the branch and folder, and the export again makes the issue without uploading the same files again.
- `tapwright bug`: `--accounts` while the daemon runs is refused (the daemon uses its own vault; the file was ignored);
  `--app` reaches the daemon, so a bug id two apps hold exports that app's bug; an export's exit is 0 when it was written
  (a saved `0 of 3` made it 1); a check that paused exits 2 even when the page keeps an earlier `0 of 3`.
- A field with no label: its value (shown as its quoted text) is hidden in explore's and the check's accessibility and
  usability findings, as a labeled field's `value=` was. Explore's JS errors are the app's own lines only. A slider's `50%`
  is no loading screen. This computer's home folder with a space in its name is cut whole (`/Users/Jane Doe`). A `from:
  "now"` page names a start only when the first step's place is known, keeps two opens of a link that lost its query, and
  a source seen again after it left the last 50 is not counted again.
- Review round 2 (PR #21): a swap a writer left half done is mended under the lock before any bug is looked up (a report
  of the same finding no longer makes a new bug over it), and a backup that can't be put back is kept, never removed. A
  check that couldn't run keeps a check another one finished meanwhile (decided under the lock). A picture added to a bug
  made again meanwhile is refused. Explore's and `from: "now"`'s picture is private when a system sheet was in front as
  it was taken (a share sheet that came up after the last read).
- Review round 3 (PR #21): a value typed in the session that is also in what the tool writes itself (a year such as
  `2026`, the word `place`, the build number, a run of a bug id's hex) no longer refuses every bug and every export until
  a restart, and a check or sighting no longer turns a kept bug's dates or id into `<typed value>` (which made it sort
  first for retention, or unreadable). The redactor and the grep gate read only the text that came from the app or the
  session (got, expected, the note, logs, frames, the component stack, the steps' words, road names, a check's reason);
  the tool's ids, times, place names, versions, builds and the page's own words are written as they are. A typed value in
  the app's text is hidden as before, and a version or build that holds a vault value is still refused. An export gates a
  bug's app text when its files are as the tool built them, and every text whole when they aren't (a page edited by hand).
- `bug_report`'s wait in `tapwright call` and the MCP server covers each run's two launch waits (up to 30 s each), so a
  check of a development build that loads slowly no longer times out while the daemon is still checking.
- A backup of a bug that couldn't be removed whole (Windows, a file held open) is never put back as the bug: a replaced
  version is renamed before it is removed, and only a whole backup is restored. The daemon's first bug call no longer
  waits up to 15 s on its event loop while the command line holds an app's bugs: retention then skips that app until the
  next call.

## 1.8.0 (2026-11-19), "the Explorer"

- New tool `explore` (and `tapwright explore`): it searches one app by itself, with no model, and reports what breaks. A
  deterministic breadth-first walk of the screens nobody has driven yet: each new place and road goes to the app's map
  (with an `explored` record per place, and a Coverage line in `map`), and the run ends with a report folder under
  `~/.tapwright/explore/<app>/<time>/` (`report.json`, `report.md`, a picture and a repro script per finding): crashes
  with their stack, error-level log lines, dead ends, slow screens, refused touches, accessibility and usability issues.
  `minutes`, `steps`, `depth`, `from`, `focus`, `fill` (test values only into fields marked `-test-safe`, or a vault
  fixture marked `"explore": true`), `continue` past a crash. It never signs in again after a reset: §25.8's `account`
  can't pass the skip floor (it would type a password and submit a form), so 1.8.0 refuses it in plain words.
- What explore never does, on the whole-phone daemon of 1.7.5: it stays in one app (the one `--apps` names, else the
  app in front; never Home, Settings, Wallet or Passwords) and never touches what its skip floor holds: Delete, Buy,
  Send, Post, Pay, Sign out and the like, a card, account, privacy and security screens, a system share sheet, a
  password field, another app, a point or a swipe. It reads an element's label, value and id (an icon button's label may
  be a glyph or an SF Symbol name such as `trash`; the id `delete-row` still holds it), and the common symbol names of
  delete, send, share, pay and sign out are floor words. A switch with no id and no label is never flipped (listed as
  skipped); a flip whose flip back a pause, a person or a locked phone prevented stops the run naming the switch and
  what it was, and so does a flip that gets no clean answer (a timeout, a dropped line, a screen that can't be read, any
  error): the switch is named as one that may be flipped. A held touch is skipped for every build only when the floor
  names its word; a hold the dry run gives without one (another app in front, a sheet seen for a moment) is retried by
  a later build. The floor is one gate checked as each move goes out, on the element
  the touch really lands on after its lookup and any scroll (a dry run meets the same gate, `force` too); a `--policy` file's words
  and its `explore.skip` list only add to it (a caller's policy is combined with `serve --policy`, never put in its
  place; a caller's `explore.submit` ids are limited to serve's list; a `tapwright call explore --policy` or `call replay
  --policy` with `repair` sends its file too, and no other call reads it). An id that carries content is kept in no action
  signature (the map and the report), as in `seen`. An alert over another app is never answered. It answers a permission prompt with its denial, by the button's name;
  submits no form; sets a flipped switch back; asks nobody. Pause and a person's input stop or hold it; a locked phone
  ends it with `locked` ("the phone reads as locked (or Notification Center is open over it)"), and explore never
  unlocks the phone (the agent may call `unlock`, then explore again). No
  picture is kept while the phone is being unlocked or Notification Center may be open. A redactor that fails hides
  the text instead of passing it on.
- Self-repairing replays: `replay` with `repair: "suggest"` adds the likely fix to a failure (a renamed, moved or hidden
  target, a new screen in the way) and tries no candidate (the script's own steps still run); `repair: "apply"` tries up to 3 candidates per break, each a real
  touch through the same skip floor (and so is its way back after a rejected one: a saved road through Sign out is never
  driven; a road a repair drives or inserts is taps only, never a toggle or a long press; the floor's app is the script's
  `app`), accepts one only when its check holds and the whole script then runs to its end,
  and keeps a repair only after the repaired file itself has replayed green from the script's fresh start, the repaired and inserted steps
  through the skip floor, the script's own unchanged steps as a plain replay runs them (apply takes about twice as long as a plain replay: the client waits up to 8 minutes, and
  nothing is kept when the client stopped waiting); then it
  writes `<script>.repaired.json` and `<script>.repair.md` beside the script (the original is unchanged). A script that
  can't start fresh (`"fresh": false`, or no app) is only suggested: `apply` and `--adopt` refuse it. A failing
  `expect`, a typing step, a native Back and a draftsOnly script are never repaired; at most 5 repairs a run; every
  trial is an audit line of kind `repair`. Adopting is the user's: `tapwright replay FILE --repair apply --adopt`
  (JUnit carries the suggestion). Recorded steps now keep `place` and `seen` (role, screen area, component, and the id's
  stem, never text, and none for an id that carries content) so a repair can tell what moved.
- A list scrolled differently is the same place (the map, routes, explore and repair). A place's key no longer counts
  the identifiers inside a scrolling container (a React Native list's cards, a header that scrolls away): it goes by the
  identifiers outside them, the lists' own identifiers, and, for a list without one, the families of its rows' ids
  (`dest-card`, never the `kyoto` of `dest-card-kyoto`). Before, Back from a detail to a list left scrolled a few rows read
  as another place, so explore called it a dead end, relaunched, and ended `cant_get_back` with little explored. Two
  screens whose lists differ stay two places. A map saved before keeps its places and keys: a read is matched to an old
  place when its fixed ids are all among the old place's ids and something beyond the tab bar agrees too (a fixed id or
  a list id that isn't the tab bar's, else the rows' families kin to the old place's own content), so a screen it never
  held (a detail pushed in a tab, whose only fixed ids are the tab bar's) becomes a new place instead of being taken for
  the tab's list; new places get the new key. Two reads with no list compare as before 1.8.0 (the part for lists is left
  out), so two screens of other kinds and tabs no longer merge on the tab bar's ids.
- `tapwright call explore` waits for its `minutes` + 6 minutes, and `tapwright call replay` with `repair: "apply"` up to 8
  minutes (run, replay and drive 200 s), as the MCP server does: before, the thin call gave up after 120 s while the run
  went on.
- `tapwright serve --policy` and `tapwright mcp --policy` read and check the file at start (its words reach explore's and
  a repair's skip floor). From 1.7.5 to 1.7.9 the flag was ignored, so a host config written by `tapwright install --policy
  FILE` whose file has since been moved or broken now stops the server from starting, with a message that says how to fix
  it (restore the file, or run `tapwright install` again).

## 1.7.9 (2026-11-19)

- `media add` takes videos: mp4, mov and m4v, told apart from HEIC pictures by their `ftyp` brand (an old .mov by its
  first atom). Up to 200 MB each, 400 MB and 5 videos a call; the picture limits are unchanged (20 MB each, 40 MB a
  call, 20 items). A video is copied into the runner's own container over house_arrest (never base64 in a request,
  never whole in memory) and the runner adds it by file, moved into the library. A file that changes between its check
  and its copy is refused. The staged folder is removed when the runner refuses the add or the copy fails; after a
  timeout (the runner's own or no answer) the runner removes the files when the library's change ends, and the next
  video add sweeps folders older than an hour (after a dropped line the reconnect stops the runner, so only that sweep
  removes them). An add whose end isn't known answers `timeout` (no answer in time) or `reconnecting` (a dropped
  line, the copy's included), and the next `media` call with the same files says so once instead of adding them
  twice. While a video is copied and imported the heartbeat waits and other calls
  answer `busy` ("a video is being added to Photos"), as for iOS's photo prompt; no other add starts until it is done,
  however long the copy takes. A pause or a person driving is checked again once the copy is done, right before the
  add goes to the runner: paused, nothing is sent, the staged folder is removed and the add answers `paused`. A vendor
  brand counts as a video by any mp4 or QuickTime compatible brand in its `ftyp` box. Videos need the runner's route
  version 7 (`tw-16.15.3.7`); an older runner answers `unsupported`, naming `tapwright setup --force`, and still adds
  pictures. The MCP client and `tapwright call media` wait up to 15 minutes. Checked on an iPhone 14 Pro Max with iOS 26.5 over USB: a 130 KB clip in 4 s, a 150 MB clip in 17 s (other calls answered `busy` meanwhile, nothing reconnected, the staging folder empty after); over Wi-Fi not yet.
- `type_text` with an empty text and `replace` (the default) clears the field, as in 1.7.8, without the empty key
  request that came back as an internal error; with `submit: true` it clears the field and then presses the submit
  key, and with `replace: false` and `submit: true` it presses the submit key alone. An empty text with
  `replace: false` and no `submit` answers `bad_params`. A recorded secure field's step whose text is still empty is
  refused on replay.
- `unlock` with no passcode saved says the phone reads as locked (or Notification Center is open over it), as the
  other answers of a lock state that may be Notification Center do.
- The unlock's limit of 3 wakes in 10 minutes that type nothing is kept in the record of attempts
  (`~/.tapwright/unlock-state.json`), so a restarted daemon or another process counts them too; a record whose wakes
  can't be read wakes nothing.

## 1.7.8 (2026-11-18)

- New tool `unlock`: an agent unlocks a locked phone with the passcode saved for it (`phone.passcode` in the file
  Tapwright is started with, `--accounts FILE`), in every mode. The agent never sees or sends the passcode, and every
  rule of the passcode unlock holds: only on iOS's lock screen with its keypad proven, never on the XCTest prompt, at
  most 2 attempts an hour and 3 a day, none after a refusal, and an audit line with the name only. With no passcode
  saved it answers `locked` and the agent asks the user. A call of its own: as a step of `run`, `replay`, `drive` or a
  journey it is refused. Every `locked` answer for a locked phone now says "call unlock (it types the passcode saved
  for this phone), or ask the user to unlock it"; the owner stops an agent that has the passcode by pausing in the
  live view. Not yet proven on a Face ID iPhone with iOS 26: there the passcode unlock didn't find the keypad in 1.7,
  and then it types nothing and answers `locked` (docs/setup.md).
- `press_button home` closes Notification Center while the phone reads as locked. iOS sets SpringBoard's lock state
  while Notification Center is pulled down over an unlocked phone, so every call, the home press that closes it too,
  was refused `locked`. Home is pressed only when a fresh read proves that sheet: its header and its Clear button on
  the screen, on one row, the header not a notification's text, and an enabled flashlight. On the dark lock screen
  nothing is pressed, and the answer says the phone reads as locked (or Notification Center is open where Tapwright
  can't prove it). A lit lock screen showing the same sheet (a notification woke it) may pass the proof, and Home there
  may wake Face ID; Pause in the live view is the owner's stop.
- While the phone is being unlocked (from the wake to the check), no picture of the screen reaches an agent:
  `filmstrip`, `compare_screen` and screenshots answer `busy` ("the phone is being unlocked"), a journey keeps no
  picture, and `tapwright record-video` leaves those frames out as it does Notification Center's (iOS's keypad shows
  each key as it is touched). The owner's live view still shows it. The keypad's keys write no trace line each.
- The unlock checks Pause and a person's input again right before the first key, and wakes the lock screen at most 3
  times in 10 minutes without typing (each wake presses Home and may swipe up: a Face ID try). After an unlock that
  found the phone not locked, and after the automatic unlock of `serve --phone`, the next call no longer reads a stale
  `locked`.
- Content another app draws inside the app in front (Safari's share sheet, X's photo picker) is listed where it is on
  the screen. XCTest gives its frames in the host view's own space, so "View More" was listed 531 points too high, and
  a tap on it opened the video behind while answering "Tapped". Frames are moved only when the tree shows it plainly:
  a direct child with the host's size at (0, 0), the host clearly away from (0, 0), on the screen and outside any
  scroll view's content (a parallax header is not a host), every frame inside the host's own space, and some clearly
  outside its place on the screen. A tap, toggle, long press, focusing tap or scroll on such an element goes out only
  when the runner's hit test (route version 6) names that element, or an element inside it, at the touch point;
  otherwise it is refused `covered` and nothing is touched. Where the frames can't be placed, elements in that view
  are never touched by their frame, even with `force` (and `back` doesn't press a bar in such a view); a tap by point
  still works. The check adds about 5 ms to a read of a deep React Native tree.
- While the app in front isn't answering, `close_app` closes it at once. Before, a reconnect attempt in the meantime
  made it answer `reconnecting: … look before acting` again and again (2 min 40 s with X). `press_button home` also
  gets through: it asks the runner for the home screen without a session, once, with a 10 s cap, and only when the
  phone says it isn't locked. With no answer in time, the answer says the home screen may still come up.
- `type_text` at a point focuses the field at that point, with or without `force`. Before, it tapped the field's
  centre, which in X's composer was under the app's floating toolbar, and the GIF picker opened. A point under the
  keyboard (even with `force`) or under a control the app draws over the field is refused `covered`.
- `type_text` with `replace` proves the field right before clearing it: it must be the one input at its place in a
  fresh read (under the agent's point, or under the focusing tap when another field shares its label or identifier),
  and the focused element's frame must be that input's. A label or identifier alone proves nothing: two posts of a
  thread share a label, and a list may repeat one identifier on every row. Otherwise the answer is `stale` and
  nothing is cleared or typed. Typing again without a tap is only for the very field typed into last.
- A field that goes away while its focus is checked answers `stale`, not `internal` (while the focusing tap's focus is
  awaited, it is checked again until the wait ends). When the keyboard was closed to
  try the focusing tap again and the field didn't survive the new read, the answer is `stale`, not `not_found`.
- The field that has the keyboard's focus is typed into even when the keyboard's accessory area is drawn over it
  (Safari's address field). No tap is made on it; if the focus has moved meanwhile, the answer is `stale`.
- `open_url` into Safari says when the link didn't show: Safari's address field shows another host, or Safari kept
  the page that was open (same tab, same page, same text). Before, it answered "opened" while Safari stayed on a video.
  A redirect to another host (a short link) gets no note.
- The keyboard reflex's short drag runs only on passive content, every point of it at least 12 pt from anything that
  takes a touch; with no such place it doesn't drag. When its touch opened another screen (X's photo picker took the
  keyboard's place, and the agent's Post, Cancel or point tap then landed on the picker), the call stops with `stale`
  and nothing else is touched. When nothing closed the keyboard, the answer says "couldn't close the keyboard first".
- A label matches as the list shows it: a no-break or narrow no-break space (iOS writes one before "PM") or a run of
  spaces counts as one plain space. A photo picker cell listed as "Video, twelve seconds, 17 November, 7:19 PM" was
  `not_found` by that label.
- `type_text` without a target types only into the app the agent's last touch or `open_app` went to. When another app
  came to the front since (Safari, after a tap in Files), it answers `stale` and types nothing; a `look` clears it.
  `open_app` also drops the field typed into last. The app in front is the one the typing's own read names, and the
  refusal keeps the app the last touch went to, so the same call again is refused again.
- `type_text`'s answer gives a field's value only as a read after the typing shows it. After a submit Safari's address
  field is another element, and the answer gave the address from before the submit as if it were the new one.
- Forgetting a reflex or a place always wins over a map save under way: an edit no longer takes a forgotten reflex
  that the save had written back into the file for one it wants (the flaky CI test on ubuntu, Python 3.10).
- Notification Center as iOS 26 shows it is recognised: a notification in a `ListCell`, or the cover sheet's date on
  the screen, proves it open (it has no title and no scroll view there). A banner or the home screen still proves
  nothing.
- The agent guide and the skill say how to close the keyboard with the tools there are, and that X disables the
  composer's Photo library button while the text holds a link (attach media first, then add the link). They don't
  suggest `submit` to close the keyboard: what Return does is up to the app (it can submit a form or send).
- Content another app draws (see above) is proven again where each touch goes: every later drag of a `scroll`, and a
  double tap's second touch. The keyboard reflex never drags a scroll view in such content, `back` never presses a
  Back button of it inside an ordinary bar, and an element of it below the screen keeps its mark, so `scroll` with
  `to: "target"` refuses one whose place can't be told.
- Typing again without a tap also checks that the focused element is still where the field is listed (an automatic
  scroll can carry it off and bring another field with its identifier to its place). `replace` after a focusing tap,
  with an identifier only one field has, clears it only where it is still under the tap, or where the content around
  it moved with it (the keyboard scrolled the form); otherwise `stale`.
- A tap by point that first closed the keyboard is checked against the read the reflex made: when a control now lies
  under the point that wasn't there when the agent aimed (the reflex's drag scrolled it there), the answer is `stale`
  and nothing else is touched; `force` touches there anyway. The app a touch is meant for is the one the newest read
  before it names, and a cover-sheet date partly above the screen's top still proves Notification Center open.
- A field the keyboard moves is typed into on the first try again (a chat composer with no label that rises with the
  keyboard, a search field that narrows as Cancel comes in): when it is the only input on the screen before and after
  the focusing tap and moved only up or down, it is the tapped one. With another input on the screen the proof by place
  stands.
- `back` with a sheet in front whose frames can't be placed is refused `covered` instead of touching beside it. While
  such a frame is listed, the keyboard reflex uses only the keyboard's own dismiss key, and a target whose place can't
  be told doesn't close the keyboard first. A refusal after a touch on the way (the reflex, a scroll to the target)
  says "nothing else was touched". `look` and `open_url` set the app that typing without a target goes to.

## 1.7.7 (2026-11-17)

- New: `tapwright record-video --out FILE.mp4 [--seconds N] [--fps N]` records the live view as an H.264 MP4 in real
  time (needs `pip install "tapwright[video]"`), until Ctrl+C or `--seconds`, and finishes the file either way. Frames
  keep their capture times (variable frame rate), so a still screen lasts as long as it did. `FILE.frames.json` gives
  each frame's `seq`, capture time in epoch ms and in the action log's ISO form, and its place in the video, so a frame
  lines up with `~/.tapwright/log/actions-*.jsonl`. A recording shows whatever is on the phone's screen: record test data.
- The recording leaves out Notification Center: `GET /stream?for=recording` sends no frame from while a notification
  read may have had it open (the live view itself is unchanged), and says so in an `X-Hides` header; the command
  refuses an older `tapwright serve`. It fails closed: from before the swipe until 3 s after the close was confirmed
  (open-ended when closing wasn't shown to work), no frame, none whose arrival the daemon can't tell, and never the
  picture that was newest at the end of a read. A recording of a quiet screen no longer ends after 30 s (keep-alive
  parts), a Ctrl+C never lands inside the encoder, queued frames are written on stop and the queue is bounded, an
  encoder that can't open for a file is skipped, and the video and its frame list appear together or not at all.
  It is a command only: no new agent tool.
- Checked on an iPhone (USB, iOS 26): a 30 s recording at 1290x2796, 584 frames, decodes cleanly, and a Notification
  Center read during it left a gap from before the swipe to 3 s after it.
- Known limit: with the AirPlay video feed (`serve --video`), a still screen next to a Notification Center read stays
  hidden, so a recording started just after one may begin with no picture until the screen changes.

## 1.7.6 (2026-11-17)

- A call whose target isn't an object (`"target": "Workouts"`) is refused as `bad_params` again, naming the target
  forms. In 1.7.5 its action-log line failed and the agent got `internal`. A log line that can't be written no longer
  replaces any refusal.
- A Back button an app lays on its navigation bar as a sibling (X's profile page) is the bar's Back: `back` finds it,
  and a tap on it is no longer refused as covered by its own bar. Content scrolled under a bar is still covered.
- The agent guide and the skill say how to press Home: `press_button {"name": "home"}`.

## 1.7.1 (2026-11-15)

- A tap on a button can recover when the runner hits passive icon/text content that the accessibility tree cannot
  place. It tries a small number of inset points and uses one only when a fresh hit test identifies the exact same
  button. The chosen point is checked again before delivery. Changed actions, other apps, known overlays and nested
  actionable controls still refuse; policy and confirmation checks still apply to the button.
- `alert {"action":"cancel"}` provides explicit recovery from a system alert when the owner asks to cancel it.
  It requires a unique enabled Cancel button and verifies the alert again immediately before pressing that button
  by name. In personal mode, an allowed app must still be in the foreground beneath SpringBoard. It returns no
  private alert text or screenshot and never accepts the alert, enters a password, or opens its settings.
  Use it as a standalone call, then `open_app` to return to the app under test.
- Recovery guidance now describes the human live viewer accurately and explains how to recover without moving
  the viewer's private key into another browser or weakening the app list.

## 1.7.0, "the Control Update" (2026-11-14)

Tapwright can now be trusted with more of the phone, for longer, with the owner in control. Shared interface:
AGENT-TOOLS 1.16.2 (sha256 ef8e7b63), frozen with Tapline.

- **Grants** (§19): standing permissions in the policy file version 2, offered in the host's dialog right after a
  person's OK, with limits per day and hour, use counts that no stalled process can undo, an edit lock, the kill switch
  (`--revoke-all`), `tapwright grants`, and a `Grants:` line in `session_report`. Some things are never grantable: a
  card, Settings' account, privacy and security panes, Passwords, Wallet.
- **The vault** (§20): a version 2 `--accounts` file holds accounts, cards, addresses, identities, notes, test fixtures
  and the phone's passcode. Every value is kept out of every answer, log, map, report and picture, in any encoding.
  `tapwright vault protect` stores it with Windows DPAPI or the macOS keychain, in a form Tapline reads too.
- **One-time codes** (§20.4, §24.3): per app and off by default. Tapwright reads a sign-in code from the notification
  of the app the setting names (Messages, Mail, …), types it once with `${otp.<app>}`, and never shows it. Tapline's host
  gets it over the proven loopback link (`POST /otp`). Checked end to end on the phone with Tapline.
- **Notifications** (§24.2): the `notifications` tool lists the given apps' notifications, newest first, and
  `{open: n}` opens one. Every other app's notification is dropped before anything sees it, and nothing is captured
  while Notification Center is open.
- **Content from others** (§21): text other people wrote is marked `(from others)` in Messages, Mail and shared Notes.
  The instructions say all screen text an agent didn't write is data. A drafts-only grant or route stops at the draft
  for a person.
- **Automations** (§22): `tapwright schedule add ROUTE --at "09:00 daily"`, `--on-file DIR` or `--on-notification APP`
  runs a saved route with no model. Only time schedules wake the PC (Task Scheduler). Runs are skipped while a person
  uses the phone; each run writes a report and an audit line.
- **The audit log** (§23): grants, approvals, vault uses, codes, schedules and exports, one line each, never a value;
  `tapwright audit-log`.
- **The whole phone** (§24): `--phone` mode for a phone kept for automation. Starter routes for Reminders, Notes,
  Calendar, Mail and Messages: `tapwright starters install`. Mail and Messages stop before Send for a person. A
  watchdog, and `doctor --unattended`.
- **The passcode unlock (experimental):** `phone.passcode` in the vault is typed only on iOS's proven lock screen, only
  at a scheduled run's start or, with `--phone`, at the start of a new call. It is never typed during a run: locking the
  phone still stops everything. At most 2 attempts an hour and 3 a day, and a refusal holds until
  `tapwright unlock-reset`. On the test iPhone (Face ID, iOS 26) it did not yet find the passcode keypad: it answered
  `locked` and typed nothing. And iOS won't reconnect over USB to a locked phone. Treat unattended runs as needing an
  unlocked phone for now.
- **Runner tw-16.15.3.5**: the tree says which field has focus, so typing into a focused field no longer opens iOS's
  caret menu. A touch is checked against what iOS would really deliver it to, so an element behind a bar is refused
  (`covered`), and a cover the tree only guessed is dropped when iOS says the touch lands on the target.
- **Found on the phone and fixed:**
  - Notification Center is read as iOS 26 lays it out.
  - A notification opens through its row's Open action.
  - A sheet's fields stay listed while the keyboard's accessory bar is up (Reminders).
  - `serve --apps` accepts an app by its name or its bundle id in every call.
  - A learned map never keeps an element id that carries content (Calendar's event titles).
- `drive` takes `look`, and an app alert's `Alert:` line carries its message (1.13.3).
- **Safety, from the release review:**
  - A one-time code is typed only into a code field.
  - Drafts-only stops at Send, Post, Publish, Reply and Comment, whatever the policy file says, and `submit` is
    refused there. Known Mail and Messages Send identifiers work with translated labels too; an unreadable grants
    file never lifts the restriction.
  - Final input checks run after banner waits and runner setup. A changed draft, revoked grant, changed touch point,
    or different actionable recipient stops delivery. Typing focuses at the point that was checked.
  - A full swipe across a list row (which deletes in Mail, Notes and Reminders) needs a person's OK.
  - Scheduled runs never overlap, and wait 90 s after anyone used the phone, including an external one-time-code
    handover. Their report metadata and displayed paths are redacted; failed folder scans keep the previous baseline.
  - Dry runs never unlock the phone. Unlock attempts have ownership tokens, and an unknown XCTest prompt stops typing.
  - Audit pruning cannot overwrite a concurrent append. Vault protection serializes writes, preserves a changed
    source file, and refuses line breaks in macOS keychain paths.
  - Schedule creation and route replacement share a lock; both grants and schedules protect the route they name.
  - Account deletion and payments are recognised by pattern, and are never grantable.
  - `tapwright audit-log` lists and deletes the audit log.
  - Every program that can read `~/.tapwright/serve.json` is trusted like you; keep it private (see the README).
- **Known limits:**
  - `notifications {open}` on a stack of one app's notifications may refuse; Notification Center is then closed, and
    `open_app` opens the app.
  - A read while a notification banner is up may say Notification Center didn't open; read again.
  - Shared spec readings beyond AGENT-TOOLS 1.16.2 are listed in docs/setup.md.

## 1.6.2 (2026-11-14)

- A WebDriverAgent session re-created in the middle of a run now gets the same settings as the first one (no waiting for
  animations such as a blinking caret, and the stream's current quality) right after it starts. Before, a tap and then
  typing after a re-created session took 3.7 to 5.0 s; now it takes 1.7 s. A quality change keeps the requested settings if the connection drops and is
  retried.
- `alert` takes only `accept`, `dismiss` or `text`. Any other action is refused as `bad_params` and names the allowed
  values; nothing from the call is put into a URL.
- Typing into a field that already has focus can still open iOS's caret menu; a fix that reads focus from the runner
  comes in 1.7.

## 1.6.1 (2026-11-14)

- A place is `place_<n>` until a person names it. Tapwright no longer names a place after a repeated navigation title
  (a private title such as "Chat with Sara" would have become a stored place name). Maps that already hold
  title-derived names keep them. Same rule as AGENT-TOOLS 1.13.2, §18.1.
- Tapwright never names a place after a navigation title, and learned roads keep no title in plain text (a native Back
  is learned as `back`). Scripts, routes and reflexes you record or define keep what you recorded.
  A native Back button is labelled with the title of the screen under it, so a road learned from a tap on it is `back`
  with no name; a road that would aim by a title (or keep one among its other names) keeps none of it. Whether a tap was
  on the Back button is decided before the screen is read again, so a screen that comes back with another title (a chat
  renamed) doesn't hide it, and only a tap on it is learned as `back` (a long press is not). A recorded script or route
  keeps its steps, waits, expectations and `ignore` entries as recorded, a title included, so it replays the same way.
- `crash` with `pull` also replaces a number, true, false or null in the report's JSON whose text is a test account's
  value (a PIN, a user id) with the placeholder, and checks the finished file; a report that still holds a value is not
  saved, and the answer says so. A road repaired during `drive` keeps none of the titles the screens showed on the way.
  A recorded step aimed by a placeholder is saved from the element the action really touched (a toggle's switch).
- A test account's password or username that a screen shows (a revealed password) is now replaced by its placeholder
  (`<tester2's password>`) in everything that leaves Tapwright, in any form (escaped, collapsed, cut): text answers and
  errors, change lists (a `(was …)` cut no longer keeps a password's end), alerts, the audit's element lines (`id=`) and
  XCTest's words, OCR lines, the live view's captions and confirmation requests, the host's OK dialog, recorded scripts
  and routes, maps (ids and title hashes), journey reports (`report.md`, `report.html`, `journey.json`, an exported
  issue's title) and the action log. Each is redacted before it is cut.
  Inside, Tapwright keeps the screen's own words, so the safety policy, typing and matching work as they do without
  accounts: a password `Delete` doesn't hide a Delete button (or an alert's Delete) from the confirmation or a block
  rule, and replacing a field's text erases all of it, not as many characters as its placeholder has. A target or an
  expectation matches the screen's words or their placeholder, so `{"text": "<tester2's username>"}` finds what an
  answer showed that way, and a script that names the value itself still replays.
  A recording never saves a selector that holds a value or its placeholder: it takes the id, else the label or text,
  else the point of the element the touch really reached (not of the list the agent had before the call, which may be
  empty before a first look). A step that can't be saved that way, or a wait or expectation on a value, refuses the save
  with a message that names the step and never the value; nothing is saved and no step is dropped without a word. A
  `compare_screen` ignore that holds a value is saved by the element's id or rectangle. As a script or route is written, only its content (labels, texts, ids, values, links) is redacted,
  never a key, a tool, the format or a `${account.…}`, so an account whose username is `tap` leaves the saved tool
  `tap`. A redacted file is checked as `replay` reads it before it is reported saved.
  Every sink is guarded where it writes, so a path that was missed can't leak: a diagnostic (an app's log line, a
  crash reason, the logs a failed step carries) is redacted before any length cut, and a value is never kept in the log
  ring; the daemon's log (`serve.log`) redacts every message and traceback with the accounts the daemon has loaded; a map
  holds no account value (the selected tab's id, a repaired road's target; the writer drops a road or replaces a value
  that still holds one, never a key); and a value that the screen's text shows without its invisible direction marks
  is redacted in that form too.
  Every shape of a value is redacted, and `holds` knows each. What is guaranteed: a value is found as it is; with
  whitespace normalized (any run of whitespace or `+` is one space, the ends may be trimmed) and direction marks
  anywhere; percent-encoded (`%HH` in either case, UTF-8); with JSON or Python escapes (`\uXXXX` and surrogate pairs,
  `\UXXXXXXXX`, `\xHH`, `\\`, `\"`, `\'`, `\/`, `\b`, `\f`, `\n`, `\t`, `\r`); and any composition of those, each
  layer a whole-text encoder (a `%r` inside a JSON crash report, a URL inside a JSON string) or a different escape per
  character, decoded pass by pass to convergence. Only those escapes are decoded: any other backslash is a literal
  character, so a password `pass\word` doesn't hide the word `password`. Every occurrence at every level, overlapping
  ones included, is mapped back to the characters it came from and redacted whole, and a log message, a traceback or a
  report shows none. Decoding stops at a work limit of 16 passes; a whitespace-separated token that
  would still change is redacted whole as `<a value encoded too deep to check>` and counts as holding a value, so
  nothing is released unchecked. Searching is linear in the text and the values. A username or password is 3 to 256
  characters (at most 256 as written, at least 3 once decoded and trimmed, so three spaces are refused) and must settle
  within the limit, and a file holds at most 32 accounts (64 values); a file that breaks this is refused when it loads,
  naming the account and the field (or the number of accounts), never the
  value. Not covered: other encodings (base64, HTML entities, a hash, a change of case, a value split by other text), and a
  backslash left bare right before an escaped character (`\` + `\x73`), which JSON and Python, and the matcher, read
  as an escaped backslash; and text around a value that ends or starts with an incomplete escape (`%2`, `\`, `\u00`)
  and so is decoded together with the value's first or last characters (boundary fusion), which the matcher catches
  in the common cases as a best effort, without a guarantee.
  A route's declared variables are filled in every string field and an undeclared `${name}` is literal text in every
  field, typed text included; a literal `${` is written `$${` in every field the recorder saves (in the copy it writes,
  so a save that fails and is tried again escapes it once), so a replay taps the element that was recorded; the save
  reads every field's literal runs decoded. A value ever
  loaded from any accounts file stays redacted for the daemon's life, even after the file changes (typing uses only the
  current ones). A crash report saved by `crash` with `pull` (and the copy `replay` puts beside a failing script) is a
  sanitized copy in the same format: each JSON document (or JSON line) is parsed and every decoded string scrubbed, so
  a value its bytes hold only escaped is caught too. The map writer redacts only content fields (never the format, a hash, a key or a
  name), and a redacted map that wouldn't read never replaces the file.
  Only escapes are case-insensitive; the value's own letters keep their case.
  A recording refuses to save typed text that holds a value from before an accounts-file reload, as it does for a current
  one, and checks typed text again at the save against the file as it is then.
  Typed account values are recorded as `${account.username}` / `${account.password}` (text that is exactly the value, a
  username in a text field, a password in a secure one); text that only holds a value is refused naming the step. A
  recorded selector is counted and checked the way the replaying tool resolves it (a toggle counts switches first), and a
  toggle that changes nothing is still recorded by its switch.
- `tapwright call TOOL -` reads its JSON from standard input as UTF-8 on every system. On Windows it was read in the
  console's code page, so Arabic or Japanese piped in was typed as mojibake. Input that isn't UTF-8 is refused, not
  sent.
- QUALITY-BAR 2.5 (`docs/QUALITY-BAR.md`).
- The spec is AGENT-TOOLS 1.13.2 (`docs/AGENT-TOOLS.md`, the same bytes as Tapline's). Besides §18.1, it says that
  pictures are free of a password only while its field stays secure (§18.6), adds `"by": "chat"` to `confirm_closed`
  for an OK given in the chat (§11.3), and marks the passcode unlock (`phone.passcode`) as planned.

## 1.6.0, "the Speed Update" (2026-11-13)

An agent on the phone should feel almost instant. A real run (10 workers, 760 calls) showed the largest cost was
outside the tools (a new process for every call), then the number of decisions, then the size of each. 1.6 goes after
all three, with no model inside Tapwright and no API key. On ground the tool knows, no model is asked anything; on new
ground a small, fast model drives and the tool remembers the way. The interface is AGENT-TOOLS 1.13, shared with
Tapline.

**A call without the plumbing**
- `tapwright call TOOL '{json}'` runs one tool in the running daemon and loads only Python's standard library, for a
  host that can't keep an MCP connection (`--apps` or `$TAPWRIGHT_APPS` for the scope, `--client`, `--json`; exit 0,
  2 for a refusal, 3 when the daemon can't be reached). Loading the MCP server once is still the fastest route.
- `tapwright serve --apps A,B` (or `--dedicated`, `--policy FILE`) is a ceiling: no call, MCP or thin, may name
  more apps than that or drop a word from the policy.
- `session_report` counts seconds, not only calls: the agent's thinking time between calls, the tool's time, by tool,
  and a line when every call came from a new process.

**Shorter answers, fewer calls**
- `brief: true` on any action, `run` or `drive` (`tapwright mcp --brief` for all): the first line, at most 12 lines
  of changes, then `…<n> more: look shows them.` A new screen lists its actionable elements and rows only.
- Steps gain `if` (do this step only when that is on screen) and `optional` (skip it when its own target isn't
  there), in `run`, scripts and routes, so one decision covers a flow with a maybe-screen. Time spent waiting for a
  person doesn't count toward a batch's 120 s.

**The map, and `drive`**
- Tapwright recognises a screen again whatever its content or language (a signature of the fixed elements, with
  the title kept only as a hash) and saves each move between screens as a road, in one readable file per app
  (`~/.tapwright/maps/<bundle id>/map.json`, or `--maps DIR` to share it with a project and with Tapline; two tools
  can write one file, merged on load). A list row's text, typed text and secure values are never in it.
- `map` lists the places, roads, routes and reflexes, shows the way to a place, and names places, adds a place's
  link, adds and removes reflexes, and forgets a place. Every full answer says `Place: <name>.`
- `drive` goes to a place by a link or the shortest chain of proven roads and answers once (`Arrived at language
  by 3 taps in 1.9 s`). It repairs a stale road by another name of the same element, plans again from another
  known place, and otherwise stops with the new error `off_route`, having touched nothing more. It never claims an
  arrival it didn't check, and every move passes the same scope, policy and confirmation as a single call.
- Routes: `record` with `route` saves a flow that starts from a named place and takes variables (script version
  2); `drive` runs it with `with`, `account` and `then` (and `by`: `any`, `taps`, `link`).
- Test accounts: `--accounts FILE` keeps named accounts on the user's computer. The agent says `account: "tester2"`
  and the tool types the values, a password only into a secure field. They are never in an answer, log, map, script or
  report, and a file inside a git work tree that git doesn't ignore is refused.
- Reflexes: the tool waits out a loading indicator before calling a target `not_found`, moves the keyboard out of
  the way, and runs the reflexes the user or agent declared for the app (one step each, never an action the policy
  flags), saying every firing.
- `alert` answers an alert that another app draws about a given app (Settings asking `Delete "Wayfare"?`), under the
  policy; a risky answer still asks a person.
- A journey in a user's eyes has no jumps, reflexes or shortcuts unless it allows them (`allow`: `drive`, `reflexes`,
  `fast_animations`).

**Agreed with Tapline after AGENT-TOOLS 1.13 (the 1.13.1 clarifications)**
- `off_screen` now means no scroll can bring the element on screen (a touch scrolls to an off-screen target by itself),
  and says to look, then target something else or report it.
- A script, reference picture, route or place name is ASCII, and one that differs from an existing name only in case is
  refused (`bad_params`, naming the existing one) before anything is written.
- A double-tap stress sends no second touch when the control's id, label or text changed after the first: it answers
  `changed`.
- A route's drive line is `Arrived at home by route sign_in in 3.2 s.`, and `session_report` flags five thin calls in a
  row, and a retry after an id's `not_found` says to target what the latest look shows.

**A driver for new ground**
- `tapwright install` and `tapwright skill install` write the driver agent `phone-driver`: a subagent on the host's
  fastest small model (Claude Code: `.claude/agents/phone-driver.md` on Haiku, low effort, the driving tools of
  Tapwright and Tapline; Codex: `.codex/agents/phone-driver.toml` on `gpt-6.1-terra`), with a short handbook:
  `map` first, `drive` when the map has the way, several moves in one `run`, read every answer whole, stop on
  `needs_confirmation`, `locked` or `paused`, and finish in five lines. `--driver-model NAME` changes the model.
  For a host with no agent files the handbook is `references/driver.md` in the skill, to paste as a brief.
- The skill's "Driving fast" gives the main agent its rules: known ground is one `drive`, unknown ground goes to
  the driver (one for the session), accounts by name, never step by step.

**A person's OK in chat, and fewer hands on the phone**
- A touch that needs a person's OK (Buy, Delete, Send...) is asked in the host's own dialog (MCP elicitation) as
  well as in the live view: Allow once or Don't allow, the first answer wins, and the screen is read again after an
  allow. `--no-dialog` turns it off for a host that can't show it. The agent can never answer it.
- A locked phone, the XCTest passcode prompt, iOS's Health sheet and an iOS alert are asked of the person the same
  way, and the call goes on by itself when it clears (up to 120 s).
- `tapwright doctor --unattended` says what would stop a run with nobody there (the phone locked with no passcode
  given, Enable UI Automation off, the computer not trusted, Developer Mode off, a low battery) and how to fix each.

**Faster touches, and a more honest read**
- The runner on the phone is now the fork `tw-16.15.3.4` (Appium's 16.15.3 with Tapwright's changes). It reads the
  screen in a compact form and checks which app is in front inside the tap itself, so a tap needs fewer round trips.
  `tapwright setup` installs it.
- The wait for a still screen is cut when the live picture already proves the screen is still, so a read right after
  a tap doesn't wait again.
- `scroll` with `to: "end"` or `"start"` sends the drags one after the other, then waits once and reads once, where
  it waited and read after every drag.
- `back` always checks that something changed, with or without a `look`, by the picture before and after and by the
  tree. When nothing changed it answers `not_actionable: no_action`, as before.
- A tap on an element that another view is drawn over is refused `covered`, as a person's finger would be stopped,
  even when that view isn't in the list (a named plain view over a button). `force` still works. iOS's scroll bars
  never count as covering.
- Elements that lie wholly off screen to the left or right (the screen before, kept under a stack navigator) are no
  longer listed.
- The note after a touch that changed nothing names the touch: `the tap was delivered…`, `the long press was
  delivered…`, `the double tap was delivered…`.
- `TAPWRIGHT_TRACE=1` writes one line of timing for each touch and each read to `~/.tapwright/trace.jsonl`, for
  finding where a slow call spends its time. Off by default; no screen content is written.
- Fixed: `type_text` and `drive` failed through MCP in a 1.6 build. A typing that doesn't land says why in the trace.

**Measured** (the same iPhone 14 Pro Max, Wayfare's benchmark lab, Tapline's runner, 1.0.0 against 1.6.0, over USB):
a tap 0.74 to 0.61 s, a toggle 0.60 to 0.42 s, a scroll by a real touch 2.05 to 1.64 s. Misses in the touch checks
(R1, R2) went from 6 to 3 of 48, and a tap on a covered element is now refused. Typing and a text look are the same
as in 1.0.0, and closing and opening a development build are not faster. Wi-Fi varies from minute to minute, and
scroll and typing over Wi-Fi came out slower in this run. The tables and the notes are in
[docs/benchmarks.md](docs/benchmarks.md).

**Not in 1.6:** fast animations, the Safari and web-page tools, the Wi-Fi radio work, unlocking the phone with a given passcode and the starter map for iOS Settings move to a later update.

## 1.5.1 (2026-11-13)

Small fixes from the first real-app runs. No new tools.

- `close_app` is faster. It ends the app through iOS's own process control, then tells WebDriverAgent, which waited a
  median of 46 s for a real app to finish quitting. The answer is the same, and a slow or failing second step is
  logged, not waited for. Without the tunnel, if iOS refuses, takes over 5 s or finds no process to end, it falls back
  to WebDriverAgent alone as before; `TAPWRIGHT_CLOSE=wda` forces that. `open_app` with a language, region or text size
  closes a running app the same way. A bundle id nothing has gives `not_found`.
- A `tap` or `long_press` that changes nothing keeps `No visible change.` and adds a note: the tap was delivered, and
  nothing on screen changed within N s, with what to try (a text field: `type_text`; a point with no element; else
  `wait_for` what you expect, then report it as a finding). Agents couldn't tell whether the touch landed, so they
  looked again and retried. iOS's Health access sheet keeps its own note.
- The skill and the agent guide say four things more: read every answer whole (never pipe a call through `head`,
  `grep` or `sed`), send known steps as one `run`, ask for the app's deep links and use them with `open_url`, and
  connect once as an MCP server (a wrapper that starts a new process for every call adds about 2 s to each call).
- React Native radio and checkbox options are listed, with their checked state (`radio "Daily" checked=true`). iOS
  gives them no accessibility trait, so they were typed `Other` and left out of `look` unless they had an id. They are
  found by React Native's role words in the label or value (`radio button`, `checkbox`, English only), so no other
  `Other` changes: a card, a scroll indicator or a plain labelled view is listed as before. `audit` flags each such
  element once: no trait, so VoiceOver doesn't announce it as a control.
- The first touch by id, label or text after `open_app` reads the screen again before it aims. The list `open_app`
  answered with can miss a search field drawn a moment later, and a row under it was touched at its centre, beneath
  the field. The row is now touched at its visible part.
- A plain `open_app` after one with a language, region or text size says what it undid:
  `Opened Example (com.example.app), back to the phone's own text size.`
- `media`: the first add, which makes iOS ask the person whether the runner may add photos, answers `needs_a_person`
  at once. Tapwright never answers that prompt itself. The runner can do nothing else until the person answers (two
  minutes at most), so meanwhile other calls answer `busy` right away instead of waiting, and Tapwright doesn't take
  the silence for a lost connection. The add finishes once the person answers, and calling `media` again with the
  same pictures picks it up rather than adding them twice.
- The journey's stop line names the errors its report counts: `Findings: none. Errors: 2 (1 not_found, 1 covered).`
- The live view's link with its key is never printed (the start line of `serve`, "already running", and `view`). An app
  around the terminal had copied such links with the key hidden as `?token=SECRET` and opened them as tabs, which
  could only fail. `viewer` leaves an open live view alone instead of opening another tab (`health` reports the
  connected pages), and no test opens a real browser.

## 1.5.0, "the Real User Update" (2026-11-13)

Apps are made or broken by whether a user can find a feature, understand it and finish it easily. An agent can now
test that, going through a feature as a real user would, and file a visual report. The interface is AGENT-TOOLS 1.12,
shared with Tapline.

**A journey, in a user's eyes**
- `journey` with a `goal` ("log breakfast by scanning its barcode") and, if useful, a `persona` and `conditions`
  (language, region, text size, network). While it runs, the agent sees what a user sees: no ids, nothing off screen,
  no jumping to a target, and icon-only buttons shown as such, with what VoiceOver says kept apart.
- The tool measures the trip: taps, screens, typing, scrolling, time (waits apart), wrong turns, dead ends, errors,
  hesitations, and the taps to the goal.
- Stress moments: leaving the app and coming back, a bad network mid-flow, a double tap, rotating, relaunching, each
  checking that the user's progress survived.

**Personas as guidance, never enforced**
- The skill shows how to build personas for the app at hand, with example personas to copy, extend or ignore (the same
  file as Tapline's). No setup is required: a journey can start with only a goal.

**Each screen against the basics**
- `ux_check`: competing choices, one clear main action, thumb reach, icon-only buttons, cut-off text, contrast, target
  size, naming that changes between screens, and error or empty states that don't say what to do. Facts first, each
  naming its element and basis; the agent adds its own judgment and says it is judgment.
- House rules (`--ux-rules FILE`): the user's own taste, as text the agent judges, or as rules the tool checks
  (`max_taps_to_goal`, `way_back`).

**A visual report**
- When a journey stops, a report folder (Markdown, HTML, screenshots, a filmstrip, marked-up findings, and a GIF of
  the journey from the live stream), with its summary in the answer and at most two key pictures. `export` puts it in a
  GitHub PR or issue, only when the user asks.

**Test pictures for photo pickers**
- `media` adds pictures to the phone's photo library for an app's photo picker, after the user's OK, and removes only
  what it added. It needs the runner this release pins, tw-16.15.3.3, which has the photo routes (`tapwright setup
  --force` installs it); an older runner answers `unsupported` and says so.

## 1.4.0, "the Fewer Steps Update" (2026-11-13)

The same check should cost an agent no more calls on the iPhone than on Android. A QA pass found iPhone lanes took
about 1.5 times the calls: failed targets, scrolling to search, detours through iOS Settings, and a `look` after every
action. The interface is AGENT-TOOLS 1.11, shared with Tapline.

**See where the calls go**
- The action log now records reads too, which agent made each call, and how long each answer was (never typed text,
  pictures or log text).
- `session_report` (and `tapwright report`): calls per tool, failures by code, and the waste to cut, with call numbers:
  a `look` right after an answer that already had the changes, retries after `not_found`, scroll hunts, and actions
  that could have been one `run`.

**One call where it took several**
- `tap`, `long_press`, `toggle` and `type_text` on an element that is off screen scroll it into view and act, in one
  call (`Scrolled to it, then tapped …`). The safety check runs before the scroll.
- `not_found` names up to 3 closest matches (`Closest: e12 button "Save draft" id=save-draft, …`).

**No more trips through Settings**
- `open_app` takes `language`, `region` and `text_size` (`xs`…`xxxl`, `ax1`–`ax5`, `system`): the app opens as if the
  phone were set that way, for that launch only, through Apple's launch arguments. Nothing in Settings changes.
- `network`: `offline`, `3g`, `lossy` or `normal`, through the phone's own network conditioner. It affects the whole
  phone, every answer says so while it's on, and it goes back to normal by itself when the agent that set it goes
  quiet, the connection drops or the daemon stops. Over Wi-Fi, `offline` and `lossy` are refused, as they would cut
  Tapwright's own link.

**Fixes from the review of this release**
- A secure field's text never reaches a recording, even when the field was below the screen: the step is saved from the
  field `type_text` really typed into, after any scroll.
- A `network` condition lives only as long as the agent that set it. The agent's MCP process sends a heartbeat every
  few seconds and a goodbye when its stdio closes; the condition is cleared on the goodbye, 20 s after the heartbeat
  stops (the process was killed), after 10 minutes without a call, and at the 30-minute cap. A condition whose
  connection to the phone closes is noticed at once. A daemon that starts and finds a condition left by one that
  crashed clears it before any agent's first call.
- One agent never clears another's condition by accident: a failing `run` clears only the condition it set, a
  replaced or ended condition is told to its owner in its next answer, and a goodbye from one agent leaves the
  other's condition alone.
- `network` checks a per-app policy against the app in front now, not the one at the last read, and refuses when the
  phone can't say which it is and a policy blocks `network` for some app.
- A plain `open_app` (or `text_size: system`) after one with a language, region or text size closes the running app
  and opens it with the defaults, and says so.
- `tap`, `long_press`, `toggle` and `type_text` with an `index` on an off-screen match follow that element through the
  scroll by its own identifier (when nothing else in the tree has it) and act on it, never on another match, and the
  policy checks the element that is touched. A match without an identifier of its own is scrolled into view and not
  touched (`stale`: look, then target it by its ref): as a list scrolls its matches move, drop and change, and an
  `index` can then name another one.

**Habits that save calls**
- The skill has `run` examples for common patterns and a "spend fewer calls" list: read the change list instead of
  calling `look`, target by id, let the action scroll, and put known steps in `run`.
- The shared benchmark (QUALITY-BAR 2.4) adds calls per check: five everyday checks on Wayfare, held to no more calls
  than Android.

## 1.3.1 (2026-11-13)

Small fixes from an app tester's pass.

- `tapwright doctor` checks where Tapwright runs from. In a git checkout with uncommitted changes it warns; with
  unresolved merge markers (`<<<<<<<`) in the package it fails. An installed package is fine, and no git means no
  check. The setup docs and the agent guide now say that QA and unattended runs use a pinned release in their own
  venv, never a development checkout.
- A "needs a person" list: `doctor` shows, under `Needs a person:`, what only the phone's owner can clear and can
  be read (the XCTest passcode prompt, a locked phone, Developer Mode off, a computer the phone doesn't trust), with
  what to do. The first answer each agent gets carries the same as `Note:` lines.
- A tool called with an argument it doesn't take is now refused over the HTTP API too: `bad_params: audit doesn't
  take labels, ocr; it takes types.` The same holds for the steps of `run` and scripts.
- `audit`: a finding whose element isn't in the screen's tree is named by XCTest's own label or id and frame
  (`an element "Total" at @16,300 120x20`) before it falls back to "the screen".
- The live view's page for a link without a valid key now says what to do (run `tapwright view`, or ask the agent to
  use its `viewer` tool), instead of one line a person couldn't act on.

## 1.3.0, "the Diagnostics Update" (2026-11-13)

A failure now comes with its cause: the app's log, its crash, and how it performed. The interface is AGENT-TOOLS
1.10, shared with Tapline.

**The app's log**
- `logs`: the app's own entries in the phone's unified log (os_log, NSLog, and React Native's console in a release
  build), from the app's process only, never another's. `level`, `grep`, `limit` and `since` narrow it; each answer
  ends with `Latest:` to pass back as `since`.

**Crashes**
- When the app crashes during a call, the answer says so in one line (`Note: the app crashed: …`), on error answers
  too; a crash found later is told once on the next answer, with its time.
- `crash`: the app's crash reports on the phone since the session began: when, the exception and the top frames,
  the app's own marked. `pull: true` copies the full report to `~/.tapwright/crashes/`.

**Performance**
- `performance`: memory and CPU of the app's process and the screen's frame rate, while waiting, around a `tap`, or
  from a cold start to the first settled screen (`launch: true`).
- In `run` and scripts a `performance` step can hold limits: `"expect": {"under": {"launch_s": 2, "memory_mb": 300,
  "drops": 0}}`.
- A limit of its own: a batch of samples already in flight when the window opens carries no timestamp, so it can't be
  told apart from the window's own and can skew a number at the very edge of the window. Samples are counted by when
  they arrive, not by when the phone took them. Samples still waiting when the window ends, or lost to a process list
  that couldn't be read, are said, and fail memory and CPU limits.

**Failures explain themselves**
- A `run` or `replay` step that fails adds the app's warnings and errors since that step began. `tapwright replay
  --junit` puts them in the test case's output, and pulls a crash report next to the script.

## 1.2.0, "the Regression Update" (2026-11-12)

A test now checks how screens look, not only what they say. The interface is AGENT-TOOLS 1.9, shared with
Tapline.

**Visual checks**
- `compare_screen`: the first call for a `name` saves the screen as a reference picture; later calls answer
  `Matches` or `Differs`, with how much changed and where (each region named by the elements it touches), and on a
  difference a picture with the changes in red. `threshold` is the percent that may change and still match
  (default 0.5); `ignore` paints out elements or areas that always change. The status bar is never compared.
- In `run` and scripts it is a check: `expect: {"matches": "home"}` on a step, or a `compare_screen` step. A screen
  that differs stops the batch as `expect_failed`, naming where it changed.
- `record` folds a `compare_screen` after an action into that step, and saves the reference pictures next to the
  script in `<script>.references/`, so a script and its pictures travel together. A `run` made while recording keeps
  its visual checks too (`expect.matches` and `compare_screen` steps). A script keeps one picture for each name, so a
  recording that compares one name in two apps is refused.
- `tapwright replay` takes `--update-references` to save new references after an intended design change. A failed
  check writes its picture to `<script>.diff/`, and the JUnit failure names it. A picture
  far larger than any screen, or one a script's reference would stretch to such a size, is refused before it is
  resized. A recording refuses an update that would change a picture it already compared, before anything is written.
- The safe write covers the reference pictures (the store's and a script's `.references/` folder) and a script's
  `.diff/` folder, and nothing else: they are written whole or not at all, and never through a link (a symlinked
  folder is refused, a symlinked file is replaced). On Linux and macOS every folder is held open while the file is
  written. On Windows the folders are checked again before and after the move, which narrows the window for a folder
  swapped for a link, but can't close it: a process running as the same user that swaps a folder at that very moment
  can still get a write through.

**Watching motion**
- `filmstrip`: several frames in one numbered picture, for animations and loading states, taken from the live
  stream. With `tap`, frame 1 is taken before the tap and the other frames follow it, so the strip shows what the tap
  sets off. A filmstrip is composed in memory. With `tapwright mcp --screenshots DIR`, filmstrips and the picture
  `compare_screen` returns for a difference are saved to that folder by the ordinary screenshot writer, which is
  outside the safe write above.

## 1.1.1 (2026-11-12)

- A touch that had to close the keyboard first failed with an internal error while a layer was open in front
  (an AutoFill menu, a sheet). Found by an app's release-candidate pass on the phone.

## 1.1.0, "the Autopilot Update" (2026-11-12)

Agents get more done per call, a session becomes a test you keep, and every touch that matters asks you
first. The interface is AGENT-TOOLS 1.8, shared with Tapline.

**A faster tap**
- Tapwright installs its own build of the on-phone runner (Appium's WebDriverAgent 16.15.3 plus a fast tap and drag,
  github.com/bo5amis/WebDriverAgent, checked by its SHA-256). Over USB a tap is 0.47 s (0.69 before) and a
  scroll 1.07 s (1.45); over Wi-Fi a tap and a toggle are within Wi-Fi's bar. `TAPWRIGHT_WDA=appium tapwright setup --force` goes back to
  Appium's runner. After upgrading, `tapwright doctor --fix` (or `setup`) sees the older runner and installs this one.

**Do more per call**
- `run`: several steps in one call, each an ordinary tool call with an optional `expect` (text, id or
  label appears or goes; a value; a timeout). It stops at the first step that fails, says which, and keeps
  that step's own error code; a missed expectation is `expect_failed`. One answer for the whole batch.
- `dry_run: true` on a touch tool or on `run`: what it would do, the safety policy included, without touching.

**From a session to a test**
- `record` saves what the agent does as a script (the agent-tools script format Tapline shares); `replay`
  runs it again.
- `tapwright replay FILE… (--apps ID[,ID] | --dedicated) [--junit OUT]` runs scripts with no agent, for CI: each
  reopens its app and waits for it, exit 0 when all held, 1 when one stopped, 2 when one couldn't start. The apps
  the scripts may use come from `--apps` (or `--dedicated`), never from a script's own `app`; with neither it
  refuses and exits 2.
- `tapwright install` takes `--policy FILE` and `--no-policy`. A rerun keeps the entry's `--policy`, `--no-policy`
  and `--screenshots`, and says so when it replaces a policy. The config file keeps its permission mode, and a
  symlinked config is written through.

**Find problems for the developer**
- `audit`: Apple's own XCTest accessibility audit of the screen (contrast, tap targets under 44x44 pt,
  missing labels, clipped text, text that doesn't scale, traits) plus duplicate ids; each issue names the
  element and the fix.
- `look` with `ocr: true` reads the text in the picture that no element carries (games, canvases, web
  views) as refs `o1`, `o2` a touch can take. Optional: `pip install "tapwright[ocr]"`.

**Safety**
- A touch on Buy, Purchase, Subscribe, Pay, Delete, Remove, Send, Post, Publish, Sign out, Log out or Erase
  needs a person's OK in the live view (Allow once / Don't allow). `tapwright mcp --policy FILE` sets your
  own words and blocks; `--no-policy` turns it off for a test phone with test data.
- A touch by position is refused as `stale` when the picture there changed since the agent's last look.
- The action log: one JSON line per action in `~/.tapwright/log/`, typed text never written, two weeks kept.

**Setup**
- `tapwright install --client claude|codex|cursor --apps …` connects an agent in one go: the MCP server and
  the skill.
- `tapwright doctor --fix` repairs the usual breaks (developer disk image, WebDriverAgent missing or its
  profile running out, the network pairing); `doctor` warns 30 days before the signing expires.
- `tapwright setup` run again skips what is done and ends with the next commands.

**Fixes**
- Closing the keyboard before a touch: the touch goes inside a list first, then a short pull on the list,
  and WebDriverAgent's slow attempt isn't repeated in an app where it failed. A control the keyboard still
  covers is refused with how to close it.
- A person's OK is taken only from the live view page, with request ids that can't be guessed.

**Live view**
- Every control by keyboard with a visible focus ring; keys on the page's own controls never reach the
  phone; screen readers hear each step; high contrast and reduced motion; the confirmation prompt.

## 1.0.0

The first release: an agent sees and drives a real iPhone from Windows, Linux or macOS, through
WebDriverAgent and a developer tunnel, over USB or Wi-Fi; the live view; personal mode.
