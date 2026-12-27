# Ribbon Medal · Odoo 18 · 18.0.2.8.1
## Personnel Overview ও Access Sync

Overview → Personal Details-এ Nameplate (English), Nameplate (Bengali), Cap Size এবং Belt Size পাওয়া যাবে। একই Overview-তে Internal Notes ও Notes from Access রয়েছে; Notes ট্যাবও আগের মতো আছে। Rack Sales অনুমতি থাকলে Cap ও Belt আপডেট করা যায়। Access-এর তথ্য সরাসরি সংশ্লিষ্ট ফিল্ডে পাঠাতে Ribbon Access Sync 18.0.1.1.5 ব্যবহার করুন। [ব্যবহার নির্দেশিকা](docs/USER_MANUAL.md)।

## সম্মিলিত উৎপাদন ও আংশিক ডেলিভারি

[Rack Operations-এর নতুন ব্যবহারবিধি](docs/PRODUCTION_100_BN.md) — একাধিক confirmed order গ্রুপ করা, Make Now, Finished Rack MOs, স্বয়ংক্রিয় supporting MO, delivery backorder ও packaging। [Developer Manual](docs/DEVELOPER_MANUAL.md)।

Personnel ফর্মের প্রথম ট্যাব এখন **Rack estimates**। ওয়্যারহাউসের নাম ট্যাবের উপরে ডানে থাকবে। অন্য ট্যাবে গেলে ছবির কার্ড ও কোটেশনের বোতাম সরে যাবে। আগের নির্দেশিকায় Rack Display বলতে এখন Rack estimates বোঝায়।

[18.0.2.7.98 · নতুন র‍্যাক ভ্যারিয়েন্ট ও আপগ্রেড পরীক্ষা](docs/RIBBON_VARIANTS_98_BN.md)

[কাস্টম র‍্যাক, বিকল্প স্টক ও ফাস্টেনিং পরিবর্তন](docs/FASTENING_97_BN.md)

[Personnel Dashboard ব্যবহারবিধি](docs/PERSONNEL_96_BN.md)

[বাংলা ফাইল সূচি](docs/RibbonMedal_Index_BN.html) ব্রাউজারে খুলুন। মডেল, মেথড, ফিল্ড, XML ID, ফাইলের পুরোনো নাম বা কাজের বাংলা নাম দিয়ে খুঁজুন। PyCharm-এ Ctrl+Shift+N দিয়ে ফাইলের পথ পেস্ট করুন। Mac-এ ⌘⇧O ব্যবহার করুন।

## 18.0.2.7.95

[Ready Stock ও Extra Production-এর বাংলা নির্দেশিকা](docs/READY_STOCK_95_BN.md)

## 18.0.2.7.94

Bulk Production, BOM Preview, স্টক প্যানেল ও Delivery Move-এর পুনরাবৃত্ত কাজ কমানো হয়েছে। [পরীক্ষার ফল ও যাচাইয়ের ধাপ](docs/PERFORMANCE_94_BN.md) দেখুন।

## 18.0.2.7.93

Bulk Order-এ একই দামের হিসাব ও একই ধরনের Quantity আপডেট একসঙ্গে করা হয়। [পরীক্ষার ফল ও যাচাইয়ের ধাপ](docs/PERFORMANCE_93_BN.md) দেখুন।

## 18.0.2.7.92

Bulk Order, BOM, Delivery এবং Rack Report-এর পুনরাবৃত্ত কাজ কমানো হয়েছে। [পরীক্ষার ফল ও নির্দেশনা](docs/PERFORMANCE_92_BN.md) দেখুন। আগের মতোই Ribbon Medal মডিউল আপগ্রেড করুন। নতুন ডেটাবেসে সরাসরি ইনস্টল করতে পারেন। VBA পরিবর্তন লাগবে না।

## 18.0.2.7.91

নতুন ফোল্ডারে দেওয়া ১১২টি ছবি যুক্ত হয়েছে। আগের সংস্করণ থেকে ২৪টি ফাইল বদলেছে। unhq, unomur, unsmil ও untaes ছবির মূল পিক্সেল অক্ষুণ্ণ রেখে PNG করা হয়েছে। Yugoslavia-এর আলাদা ছবি untaes_yugoslavia.png আগেরটি রাখা হয়েছে।

ডেটাবেস ও filestore ব্যাকআপ নিয়ে টেস্ট কপিতে ribbon_medal ফোল্ডার বদলান। Odoo পুনরায় চালিয়ে Ribbon Medal আপগ্রেড করুন। আপগ্রেডে ক্যাটালগের ছবি পুনরায় লোড হয়। প্রয়োজনে Configuration → Reload Module Images চালান। Odoo-তে হাতে দেওয়া ছবি সুরক্ষিত থাকবে। আগে তৈরি র‍্যাকের সংরক্ষিত ছবি নিজে থেকে বদলাবে না।

## 18.0.2.7.90

ডেটাবেস ও filestore ব্যাকআপ নিয়ে প্রথমে টেস্ট কপিতে আপগ্রেড করুন। Access import-এর জন্য RibbonAccessSync 18.0.1.1.4 ব্যবহার করুন। উভয় মডিউল আগে থেকেই ইনস্টল থাকলে একই রান-এ -u ribbon_medal,ribbon_access_sync --stop-after-init ব্যবহার করতে পারেন।

- data/rm_ranks_data.xml আপনার দেওয়া ১৬টি Police পদের ফাইল। Sr SP-এর level ১২। আগের ডিফল্ট মান থাকলেই ওপরের চারটি পদের level আপডেট হয়।
- data/access_ranks.csv-এ অতিরিক্ত পদ আছে। একই Force-এ একই code বা নাম থাকলে নতুন রেকর্ড তৈরি হয় না। স্থানীয়ভাবে নিষ্ক্রিয় করা পদও অপরিবর্তিত থাকে।
- অতিরিক্ত Police পদগুলোর level পুরোনো সমতুল্য পদ অনুযায়ী প্রস্তাবিত। অন্য বাহিনী ও AIG-এর level নির্ধারিত না থাকায় ০ রাখা হয়েছে। কর্মস্থল বাছাইয়ের আগে আপনার স্থানীয় নিয়ম অনুযায়ী level যাচাই করুন।
- Mapping দেখতে ribbon_access_sync/rank_map.csv খুলুন। কর্মীর Rank পরিবর্তন করতে Personnel ফর্ম ব্যবহার করুন। বিদ্যমান Rank ইমপোর্টে বদলাবে না।

## আগের রিলিজ 18.0.2.7.89

ডেটাবেস ও filestore ব্যাকআপ নিয়ে প্রথমে টেস্ট কপিতে আপগ্রেড করুন।  আগের মডিউল আনইনস্টল করবেন না।

- Personnel → Phone / Mobile দিয়ে দুটি ঘরেই খুঁজুন। পূর্ণ বাংলাদেশি নম্বর দেশীয় বা আন্তর্জাতিকভাবে লিখতে পারেন। আংশিক অনুসন্ধান মূল লেখায় মেলে।
- Specials from Access DB সরানো হয়েছে। অর্জন দেখতে Acquisitions খুলুন।
- Preferred fastening ফাঁকা রাখলে Odoo-র বিক্রয় ইতিহাস অগ্রাধিকার পাবে। তা না থাকলে Access-এ বেশি ব্যবহৃত পদ্ধতি প্রস্তাব করা হবে। সংখ্যা সমান হলে কোম্পানির ডিফল্ট। নিজে দিলে সেই পছন্দ অগ্রাধিকার পাবে।
- Configuration → Customer Review Settings-এ ম্যানেজার কোম্পানির জন্য ১ থেকে ১০ পর্যন্ত প্রতিটি স্কোরের পটভূমি ও লেখার রং বেছে নিতে পারবেন। Save করুন। Reset colors to defaults শুধু রং বদলায়।
- একই পাতায় মালিক, কর্মী অথবা অভ্যন্তরীণ গ্রুপ যোগ করুন। ব্যক্তির নম্বর স্থানীয় বা +দেশকোডসহ দিন। গ্রুপের ক্ষেত্রে শুধু পরিচিত নাম দিন।
- স্কোরে ক্লিক করে সর্বশেষ মন্তব্য ও প্রাপক দেখুন। Open WhatsApp চাপলে মন্তব্য লিংকে যায়, তাই ব্রাউজার হিস্ট্রিতেও থাকতে পারে। গ্রুপ হলে সঠিক চ্যাট নিজে নির্বাচন করুন। পাঠানোর আগে প্রাপক নিশ্চিত করে Send চাপুন। ভুল নম্বর বা গ্রুপ নির্বাচন এড়াতে গ্রাহকের সঙ্গে অভ্যন্তরীণ মন্তব্য শেয়ার করবেন না।

## 18.0.2.7.88-এ যা বদলেছে

Bulk Order → Personnel-এর কলাম মেনু থেকে আগের Points per Rack চালু করতে পারবেন।

অবসর হলে Service Confirmation Date থেকে Retirement Date পর্যন্ত পূর্ণ বছর ও মাসের সঙ্গে অবসরের তারিখ দেখায়। কর্মরত থাকলে দিনও দেখা যায়। Rack Report-এর Production Copy-তে প্রতিটি রেকর্ড একটি সারির মধ্যে রাখা হয়েছে। পুরো একটি পৃষ্ঠার চেয়েও বড় রেকর্ডে পৃষ্ঠা ভাগ হতে পারে।

data/rm.prb.csv-তে Shadhinata-এর পর RAB/SRB Mission আছে। প্রাথমিক রেট Shadhinata থেকে নেওয়া হয়েছে। প্রয়োজন হলে Point Rates-এ পর্যালোচনা করুন। মূল seniority নিয়ম অক্ষুণ্ণ। Access থেকে SpecialRibon 7 পাঠাতে ribbon_access_sync 18.0.1.1.2 ব্যবহার করুন। দুইটি ইনস্টল করা থাকলে টেস্ট কপিতে -u ribbon_medal,ribbon_access_sync দিন। আগের কনফিগার করা VBA অপরিবর্তিত থাকবে।

## কোন কাজ কোথায়

| বিষয় | মূল ফাইল |
|---|---|
| কর্মীর তথ্য, চাকরির বয়স, র‍্যাক | [res_partner.py](models/res_partner.py) ও [ফর্ম](views/res_partner_views.xml) |
| একই টেবিলে ব্যক্তিগত Award ও Mission | [rm_personal_acquisition.py](models/rm_personal_acquisition.py) ও [আলাদা ভিউ](views/rm_personal_acquisition_views.xml) |
| সার্ভিস, ব্যাচ, অবসর ও বাদ দেওয়া পদক | [SQL লেজার](report/rm_acquisition.py) ও [লাইভ প্রিভিউ](static/src/utils/rack_ledger.js) একসঙ্গে পরীক্ষা করুন |
| রিবন, পদক ও এক্সটেনশন | [PRB](models/rm_prb.py), [সজ্জা](models/rm_decoration.py), [অ্যাটাচমেন্ট](models/rm_attachment.py) |
| ফাইল থেকে তালিকা | [ইমপোর্ট](wizard/rm_bulk_order_import.py), tools/personnel_*.py |
| বাল্ক অর্ডার | [ব্যাচ](models/rm_bulk_order.py), [ব্যক্তি মেলানো](models/rm_bulk_order_line.py), [রেট](models/rm_bulk_order_rate.py), [কোটেশন](wizard/rm_bulk_quote_preview.py) |
| মূল্য | [মূল্যতালিকা](data/point_rates.csv), [CSV যাচাই](tools/rate_file.py), [রেট প্রয়োগ](models/rm_prb_rates.py) |
| স্টক ও উৎপাদন | [র‍্যাক লাইন](models/rm_rack_line.py), [অর্ডার লাইন](models/sale_order_line_workflow.py), [MO](models/mrp_production_workflow.py), [ডেলিভারি](models/stock_picking_workflow.py) |
| প্রিন্ট | report/ ফোল্ডারে *_reports.xml দিয়ে অ্যাকশন ও *_templates.xml দিয়ে প্রিন্টের বিন্যাস |
| মেনু, অনুমতি | [মেনু](views/ribbon_medal_menus.xml), [গ্রুপ](security/ribbon_medal_groups.xml), [রেকর্ড রুল](security/ribbon_medal_security.xml), [ACL](security/ir.model.access.csv) |
| আগের আপগ্রেডের সমস্যা | [PRB সুরক্ষা](models/ir_model_data.py), [পুনরুদ্ধার](docs/upgrade/RECOVERY_86.md), migrations/18.0.2.7.84/ |

সাধারণ মডেল models/ ফোল্ডারে। বড় মডেলের আলাদা কাজের জন্য একই নামের শেষে _workflow, _rates, _bulk বা _checkout আছে। একই ফর্মের অধীন ছোট লাইন মডেল মূল মডেলের সঙ্গেই থাকে। উইজার্ড ও তার ভিউ wizard/ ফোল্ডারে। সাধারণ হিসাব tools/ ফোল্ডারে। Owl কম্পোনেন্টের JS, XML ও স্টাইল static/src/components/ ফোল্ডারে একসঙ্গে আছে। লোডের ক্রম __manifest__.py এবং সংশ্লিষ্ট __init__.py ফাইলে দেখুন। পুরোনো নোট docs/archive/ ফোল্ডারে রাখা হয়েছে।

## দৈনন্দিন কাজ

Bulk Orders-এ Order or Filename অথবা Personnel Name, BP or Mobile নির্বাচন করে খুঁজুন। দ্বিতীয়টি আমদানি করা নাম, BP ও মোবাইল এবং সংশোধিত BP ও মোবাইল খোঁজে। বাংলা নামও খোঁজা যায়। Needs Review থেকে Review চাপুন। Preparation Incomplete ফিল্টারে অসমাপ্ত কাজ খুলে Continue Preparation চাপুন। No Quotation দিয়ে কোটেশন তৈরি হয়নি এমন অর্ডার দেখুন। র‍্যাক, পয়েন্ট ও এক্সটেনশনের মোট পরিমাণ দরকার হলে তালিকার কলাম মেনু থেকে চালু করুন।

Prepare Rack Lines-এ প্রক্রিয়া করা সারির মধ্যে সমস্যাযুক্ত সারিও গণনা হয়। Pause চাপলে চলতি ব্যাচ শেষ হবে। সংযোগ বিচ্ছিন্ন হলে Retry চাপুন। একই সমস্যা আবার হলে অর্ডারে ফিরে ত্রুটি দেখুন। Create Quotation আগের মতোই আলাদা ধাপ। [আগের ব্যবহার নির্দেশিকা](docs/USER_MANUAL.md) ঐতিহাসিক তথ্য হিসেবে দেখুন।

## আপগ্রেড ও যাচাই

1. ডেটাবেস, filestore, বর্তমান অ্যাডঅন এবং স্থানীয়ভাবে পাল্টানো ছবি ও CSV ব্যাকআপ নিন। টেস্ট কপিতে প্রথমে পরীক্ষা করুন। পুরোনো ও নতুন দুটি ribbon_medal একই addons_path-এ রাখবেন না।
2. টেস্ট সার্ভার বন্ধ করে পুরোনো ফোল্ডার addons_path-এর বাইরে সরান। ZIP থেকে সম্পূর্ণ ribbon_medal বসান। স্থানীয় কাস্টমাইজেশন আলাদা করে মিলিয়ে নিন। মডিউল আনইনস্টল করবেন না। অন্য কাস্টম অ্যাডঅন পুরোনো Python ফাইল থেকে সরাসরি import করলে সূচি দেখে বদলান।
3. Windows-এর Odoo virtual environment থেকে server ফোল্ডারে নিচের কমান্ড চালান। নিজের কনফিগ ও টেস্ট ডেটাবেসের নাম বসান।

```powershell
python odoo-bin -c odoo.conf -d TEST_DB -u ribbon_medal --stop-after-init
```

4. সফল হলে সার্ভার চালু করে Ctrl+F5 চাপুন। পুরোনো ও নতুন Award ও Mission সংখ্যা, সংরক্ষিত অ্যাটাচমেন্ট, আর্কাইভ এবং PRB 567-এর র‍্যাক লিংক মিলিয়ে নিন। All Personal Acquisitions → Needs Review দেখুন। পুরোনো টেবিল নিজে মুছবেন না।
5. একই কর্মীর একাধিক পদক, অবসর, বাদ দেওয়া পদক, শূন্য মূল্য, আলাদা মেডেল সাইজ, র‍্যাকের ছবি ও প্রিন্ট পরীক্ষা করুন। বাল্ক অর্ডারে ডুপ্লিকেট, Pause, Retry, Backorder, কোটেশন, স্টক, উৎপাদন, ডেলিভারি এবং গ্রাহকের নিজস্ব পদকের স্টক হিসাব মিলিয়ে নিন। ব্যবহারকারীর অধিকার অনুযায়ী পৃথকভাবে পরীক্ষা করুন।
6. আগে টেস্ট কপিতে ফল মিললে লাইভে একই প্রক্রিয়া অনুসরণ করুন। ফিরতে হলে একই সময়ের কোড, ডেটাবেস ও filestore একসঙ্গে ফিরিয়ে আনুন।

MS Access-এর আলাদা ইমপোর্টার এই প্যাকেজের বাইরে। Access-এর 87-কে ফাঁকা রাখার নিয়ম উৎসের ইমপোর্টারে যাচাই করুন। Odoo-র অভ্যন্তরীণ ID 87-কে ফাঁকা করার নিয়ম যোগ করা হয়নি। create_date বা কোনো Access তারিখ আমদানির পরিবর্তন নেই।

[পরীক্ষা ও সীমাবদ্ধতা](docs/upgrade/VALIDATION_87.md) · [ফাইল পরিবর্তনের তালিকা](docs/FILE_MOVES.md)
