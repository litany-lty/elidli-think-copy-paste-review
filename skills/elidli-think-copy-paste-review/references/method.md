# 四步法

**真正思考 → 复制 → 粘贴 → 验收**

李丰一（@elidlicom） · [English](#the-four-steps)

这四步来自李丰一的文章《毫无保留：一夜做出3D动画之后，我总结了一套通用方法，适用于制造一切》。作者把它叫作“CV 大法”。写程序时，我们常常选中一段有用的代码，粘贴到自己的项目里，改一改，再跑起来试试。做别的事也可以这样。

拿一件你真正想做的事，在纸上写四行。也可以和同伴交换检查，或把文末的指令连同材料交给 AI。

## 写下你的四行

### 真正思考

我到底想要什么？它是什么，能干什么？

“是什么”想的是表现，你想看到、听到、感到什么？“干什么”想的是功能，它能带来什么变化？一条交接消息可以读起来像同事随手写的便条，又让接手人马上知道下一步做什么。

### 复制

我要留什么、舍什么？哪里可以自由发挥？

复制的本质是选择。可以从一份旧稿选语气，从一次成功经验选做法，再写清最不想要的东西。没有参考，就试一个小猜想。

作者曾让 AI 自由发挥，结果金龙变成了绿龙。下次就说具体些，保留金色，排除绿色，云雾的形态可以探索。他说的“80% 是预期，20% 是惊喜”是创作体会，留多少空间由你定。

### 粘贴

先做哪一版？这轮最值得改什么？

选中的东西要改到适合你。先做能试的一版，写出那条消息、试做一道题、跑通一小段程序。把“太硬了”这样的感觉落到某一句、某一处或某个动作上。优先解决这一类问题，顺手找一遍同类遗漏，再确认已满意的部分还在。

### 验收

我满意吗？用起来怎样？下一轮改哪里？

让 AI 先复算、排错、对照要求。再由你亲自看、听、用，判断它是不是你要的。一个阶段可以验收很多次。把想保留的部分和下一轮最想改的地方说清，重新选择、调整、再试。够用了就停。

## 看看别人可以怎么填

以下都是示例。最后一栏给出检验办法，实际结果由使用者记录。

| 事情 | 真正思考 | 复制 | 粘贴 | 验收 |
|---|---|---|---|---|
| 出门不落东西 | 明早八点前带齐钥匙、工牌和门卡出门，省得回家取。 | 出差时把证件放在随身包的同一格，就很少漏带。管用的是固定位置。 | 今晚选好明天的背包，把三样东西放进同一个内袋。换包时一起转移。 | 明早记下出门时间，看看是否赶在八点前出门。有没有为取东西折返？ |
| 交接一件工作 | 接班人看完一条消息，就知道该做什么、何时做、出问题找谁。 | 借用上次顺利交班的做法，把下一步和备用方案写在一起。 | 写给小夏的消息可以是“明早九点试一下西厅投影。连不上就换备用线，仍有问题找前台小林。” | 请小夏说说第一步和两次失败后的处理办法。哪处还得追问，就补哪处。 |
| 学会算折扣 | 看到新标价和折扣，能自己算出实付金额，也能讲清原因。 | 例题里八折付原价的八成。先找要付的比例，再乘原价。 | 原价 80 元，打七五折。每 100 元付 75 元，所以 80 × 0.75 = 60 元。 | 换成 120 元打六折，先独立算，再用“省了 48 元”反推，实付应为 72 元。 |
| 修复空行计数 | 名单里有空行时，导入人数仍然准确。重名的两个人都要保留。 | 现有预览会先去掉行首尾的空白，再跳过空行。复用同一个判断。 | 让导入和预览共用有效行判断。先用两条同名记录，中间夹一行空格来试。 | 预览和导入都应为 2。再试空文件和正常名单，并核对原来的顺序。 |
| 选活动场地 | 让 12 人参加读书会，能围坐交谈，场租最多 300 元。 | 上次大家听得清，因为座位能围成一圈。借用这个判断标准。 | 假设甲场地 260 元但座椅固定排成三排，乙场地 290 元且能围坐。暂选乙。 | 订前确认总价、可用时段和 12 人围坐的布置。任一条件不满足就重新比较。 |
| 做一张海报 | 像一张安静的旧书签，手机上也能一眼看清活动、时间和地点。 | 留下旧书签的纸色，借车站路牌的层次。舍掉促销字样，插画可以自由画。 | 先写“周末旧书市集”和“周六下午两点，西门广场”。这轮只改字号和间距，保留纸色。 | 请朋友看手机缩略图，复述三项信息。我再看那股安静的感觉还在不在。 |

## 复制给 AI

把任务写在这段话前面或后面。已有草稿、例子、限制或反馈就一起附上。

```text
请用我使用的语言，按“真正思考、复制、粘贴、验收”帮我把这件事做完。

我到底想要什么？从“是什么”和“干什么”两面弄清想要的感受和实际效果。只追问会改变方向的关键信息。
从参考和经验里选择有用的部分，辨清我要保留什么、排除什么、哪里允许发挥。没有参考时，提出能试的猜想。
按我的条件做出可用的一版。简单的事直接完成，复杂的事尽早给我看关键部分。每轮优先解决一类问题，修一处就检查同类问题，保护我已经认可的地方。
先自行检查、修正并复验，说明实测结果和待验证之处。成品是否合我心意由我判断。根据我的反馈继续打磨，直到满足目标。

只展示对我有用的结果和依据。用我手头的工具就能做的事，直接做。
```

---

# The four steps

**Think → Copy → Paste → Review**

Li Fengyi (@elidlicom) · [中文](#四步法)

Li Fengyi developed this method while making a 3D animation. He calls it the “CV” method after the shortcuts for copy and paste. Choose something useful, adapt it and try it yourself. Write four lines on paper, compare notes with a teammate or use the prompt below.

## Write four lines

### Think

What do I want it to be and do?

Describe the experience and the effect. What should someone see, hear or feel? What should they be able to do? A handover can sound like a note from a colleague and make the next action obvious.

### Copy

What will I keep, leave out or vary?

Copying starts with a choice. Take the tone from a draft and a useful step from a past attempt. Decide what to exclude. Without a reference, try a testable guess.

When an AI turned his golden dragon green, the author learned to name the boundaries. Keep the gold, rule out green and experiment with the clouds. His “80% expectation, 20% surprise” describes a creative experience. You decide how much room to leave.

### Paste

What can I try now? What matters most this round?

Make something you can try. Write the message, solve a problem or run the code. Pin a vague concern to a specific phrase, example or action. Focus on one kind of issue, look for similar cases and recheck what already worked.

### Review

Does it work and feel right to me? What would I change?

An assistant can check the facts, test the work and fix mistakes. Try the result yourself and decide whether it feels right. Each stage can take several reviews. Keep what you like and use your feedback to choose what to try next.

## Worked examples

The final column suggests checks. Record your own results after trying them.

| Task | Think | Copy | Paste | Review |
|---|---|---|---|---|
| Leave on time | Leave by eight with my keys, badge and door card in one trip. | My travel documents rarely go missing when I keep them in the same pocket. | Put all three in the inside pocket of tomorrow’s bag tonight. Move them together if I switch bags. | Check the pocket at the door and note the time. Did I leave by eight? Did I have to come back for anything? |
| Hand over a task | The next person should know what to do, when to do it and who can help. | Our last handover worked because the next action and the backup plan appeared together. | “Sam, test the west hall projector at nine tomorrow. If it fails, try the spare cable, then call Lin at reception.” | Ask Sam to describe the first action and what to do if both attempts fail. Fill any gaps. |
| Learn discounts | Work out a sale price for an unfamiliar example and explain why. | An example with 20% off leaves 80% to pay. Find the fraction to pay first. | With 25% off an item priced at 80, pay 75% of the price. 80 × 0.75 = 60. | Try 40% off 120. Check by subtracting the saving of 48. The answer should be 72. |
| Fix a row count | Import the correct number of names despite blank lines. Keep people who share a name. | The preview already trims whitespace and skips empty rows. Reuse that rule. | Share the row check between import and preview. Try two identical names with a line of spaces between them. | Both counts should be 2. Check an empty file, a regular list and the original order. |
| Choose a venue | Seat 12 readers in a circle for a book club, with a budget of 300. | Last time, everyone could hear because the chairs formed a circle. Use that criterion. | A costs 260 with fixed rows. B costs 290 with movable chairs. Choose B provisionally. | Before booking, verify the full price, the time slot and a circle of 12 seats. Reconsider if any check fails. |
| Design a poster | Give it the quiet feel of an old bookmark. Make the event, time and place clear on a phone. | Keep the paper color and borrow the hierarchy of a station sign. Leave out sales language. Experiment with the illustration. | Set “Used book fair” above “Saturday at 2 pm, West Gate Square”. Adjust type size and spacing this round. Keep the paper color. | Ask a friend to recall all three details from a thumbnail. Then decide if the poster still feels quiet to me. |

## Prompt for an AI assistant

Add your task and any relevant drafts, examples, constraints or feedback.

```text
Help me complete this task in my language using Think, Copy, Paste, Review.

Clarify what I want it to be and do, including how it should feel and the effect it should have. Ask only questions that change the direction.
Select useful parts from references and experience. Identify what to keep, what to exclude and where to experiment. If there is no reference, start with a testable guess.
Adapt it to my situation. Deliver simple results directly. For complex work, show a meaningful early version. Focus on one kind of issue at a time, look for similar cases and protect what I have approved.
Test, fix and check again. Tell me what you verified and what remains open. Let me decide whether the result is right for me. Use my feedback to guide the next round.

Show the result and the evidence I need. Use the tools available to finish what you can.
```

<details>
<summary>使用许可 · MIT License</summary>

MIT License

Copyright (c) 2026 李丰一 (@elidlicom)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

</details>
