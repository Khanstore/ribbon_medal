# Ribbon Medal 18.0.2.8.0 — সম্মিলিত উৎপাদন

## প্রথম ধাপ — কোটেশন ও স্টক

Personnel বা Bulk Order থেকে আগের নিয়মেই কোটেশন তৈরি করুন। স্টক দেখুন, Fulfillment Choice নির্বাচন করুন। Confirm করলে ডিজাইন, মূল্য, পরিমাণ ও ব্যক্তির তথ্য স্থির থাকে। Stock Only-এর বিদ্যমান রিজার্ভেশন যথারীতি কাজ করে; কোনো নতুন MO প্রয়োজন হয় না। Mixed-এর প্রাপ্ত স্টক আগেই রিজার্ভ হতে পারে। Manufacturing-only লাইনের বাকিটা পরিকল্পনায় আসে। একাধিক কোটেশন একই কোম্পানি ও ওয়্যারহাউসে নিশ্চিত করুন।

## দ্বিতীয় ধাপ — Combined Production Planner

Rack Operations → Combined Production Planner অথবা নিশ্চিত Sale Order → Combined Planner।
ওয়্যারহাউস নির্বাচন করে Load / Refresh Requirements চাপুন। শুধুমাত্র নিশ্চিত, অবশিষ্ট এবং আগের সক্রিয় MO-তে না থাকা ডিজাইনগুলো দেখাবে।

| কলাম | অর্থ |
|---|---|
| First Delivery | গ্রুপের সবচেয়ে আগের প্রয়োজনীয় ডেলিভারি |
| Recipients | অন্তর্ভুক্ত বিক্রয় লাইন সংখ্যা |
| Outstanding | আগে ডেলিভারি/রিজার্ভ করা বাদে বাকিটা |
| New Stock Allocation | এখনকার ফ্রি স্টক থেকে সম্ভাব্য বরাদ্দ |
| To Manufacture | প্রকৃত নতুন উৎপাদনের চাহিদা |
| Make Now | এই ব্যাচে কত সেট উৎপাদন করবেন; প্রয়োজনে কমান |
| Extra Stock | সম্পূর্ণ চাহিদা এই ব্যাচে তৈরি হলে তার অতিরিক্ত রেডি স্টক |

একই পণ্য, frozen recipe, fulfillment choice ও special instructions এক হলে গ্রুপ হবে। আলাদা ফাস্টেনিং, সাইজ, backing বা attachment যার ফলে recipe আলাদা, তা আলাদা থাকবে। Customer-supplied medal এর লাইন অন্যদের সঙ্গে মিশবে না; সম্পূর্ণ লাইনের উৎপাদন প্রয়োজন এবং যৌথ planner-এ extra stock দেওয়া যায় না। তারিখের অগ্রাধিকার: আগে ডেলিভারি তারিখ, তারপর আগে নিশ্চিত হওয়া অর্ডার, এরপর লাইন ID। তারিখ না থাকলে পরে। আগে থাকা স্টক reservation জোর করে অন্য কাউকে দেওয়া হবে না।
স্টক ও অর্ডার বদলে গেলে reload চাইবে। এই পদ্ধতি এক ধাপের delivery warehouse এবং Rack Sales + Rack Production অনুমতি চায়।

উদাহরণ: Rack #1-এর মোট ১০ সেট দরকার; Make Now = ৬। ৬ সেটের একটি MO হবে এবং অগ্রাধিকারপ্রাপ্ত গ্রাহকদের চলতি উৎপাদন বরাদ্দ হবে। এই MO সম্পন্ন করার পর planner খুলে অবশিষ্ট ৪ সেট পরিকল্পনা করুন। একই তৈরি হয়ে যাওয়া MO-র frozen পরিমাণ বদলাবেন না।

## তৃতীয় ধাপ — Finished Rack MOs

Rack Operations → Finished Rack MOs। শুধু সম্পূর্ণ Ribbon Rack, Tunic ও Messkit Medal Rack দেখা যাবে। Supporting MOs মেনুতে line/part কাজ প্রয়োজন হলে আলাদাভাবে দেখুন। সাধারণ Odoo Manufacturing app-এর নিজস্ব সব MO অক্ষুণ্ণ রয়েছে; সেখানে Finished Racks বা Rack Lines / Medal Parts filter ব্যবহার করুন।

একটি বা একাধিক Finished MO সিলেক্ট করে Print → Combined Manufacturing Sheet। প্রথমে কাজের সারসংক্ষেপ (একাধিক MO হলে), তারপর ডিজাইন ও recipient allocation, এবং supporting/raw components। প্রতিটি recipient-এর order, original bulk serial, rank, name, BP, due date ও run quantity থাকবে।

বাস্তবে সম্পূর্ণ নির্ধারিত ব্যাচ তৈরি হলে Mark as Done। উপকরণ যথেষ্ট হলে supporting MO dependency order-এ স্বয়ংক্রিয়ভাবে শেষ হবে। উপকরণ কম থাকলে shortage review খুলবে; সত্যিই মাল ব্যবহার/নির্মাণ করেছেন এবং অনুমতি আছে তখনই Force Availability & Complete করুন। এটি negative stock তৈরি করতে পারে; lot/serial tracking বাইপাস করে না। সমাপ্তি এবং stock posting Odoo পরিচালনা করে। Sale Order-এ linked finished MO এবং লাইন অবস্থা দেখুন। বহু অর্ডারের যৌথ MO এক Sale Order থেকে সম্পন্ন না করে Finished Rack MOs থেকে করুন। একই MO-তে অন্য অর্ডার জড়িত অবস্থায় একক লাইন বাতিলের নিরাপত্তা বাধা বজায় রয়েছে; একসঙ্গে সংশ্লিষ্ট লাইন রিভিউ লাগে।

## চতুর্থ ধাপ — আংশিক হস্তান্তর

Delivery Order → Validate বা control centre → Deliver। হস্তান্তর উইজার্ডে Deliver Now কলামে reserved সেট থেকে প্রকৃত সংখ্যা দিন। অন্য লাইনে ০। নাম, প্রতিনিধি ফোন এবং প্রয়োজন হলে স্বাক্ষর দিন। Confirm Handover & Deliver করলে শুধু নির্বাচিত পরিমাণের transfer শেষ হবে; বাকিটা Odoo backorder-এ যাবে। Backorder enabled (Ask/Always) থাকতে হবে। প্রতিবারের রিসিভার এবং রসিদ আলাদা। Mixed non-rack transfer ও tracked items-এর detailed operations আগের নিরাপত্তা যাচাই মেনে চলবে। 
অসম্পূর্ণ mixed line-এর stock প্রথমে planner দিয়ে প্রয়োগ করে নিতে হবে; অনারম্ভিত লাইন হস্তান্তর করা যায় না।

## Personnel ও Packaging

ছবির নিচের বাম তুলনা বাটন = অর্জিত মূল ডিজাইন বনাম নির্বাচিত customised ডিজাইন। ডান বাটন/ছবি = বর্তমানে নির্বাচিত ডিজাইন বনাম সর্বশেষ confirmed order; পূর্বের অর্ডার না থাকলে বর্তমান ডিজাইন বড় করে দেখাবে।
Print → Rack Packaging Labels এখন এক অর্ডারে প্রতি ব্যক্তির জন্য এক লেবেল; নাম, পদ, কর্মস্থল, BP, Ribbon (Pin/Velcro), Tunic, Messkit, QR, order ও package barcode। এটি সব ordered সেটের packing label, কোনো নির্দিষ্ট partial delivery receipt নয়। Barcode scanner মূল order খুলবে। ৮৮mm label layout পূর্বের A4 report-এর মধ্যে; physical printer-এ প্রিন্ট স্কেল পরীক্ষা করুন।

## আপগ্রেড পরীক্ষা

ডেটাবেস ও filestore backup নিয়ে test database-এর addons-এ আগের ফোল্ডার প্রতিস্থাপন করুন। Odoo restart করে module upgrade করুন। একই কোম্পানি/warehouse-এ দুটি অর্ডারে একই product দিয়ে ২+২ সেট থেকে ৩ সেট তৈরি, earliest due line ২ এবং পরের লাইন ১, পরের planner-এ বাকি ১, partial delivery ও দ্বিতীয় হস্তান্তর, stock-only, shortage এবং ready-stock যাচাই করুন। পুরোনো shared MO-গুলো আগে যেমন ছিল তেমনই থাকবে। পুরোনো অসম্পূর্ণ recipe snapshot-এর জন্য পূর্বের Start This Order workflow ব্যবহার করুন।

স্বতন্ত্র Python helper tests, Python syntax, XML ও manifest validation করা হয়েছে। এই পরিবেশে Odoo 18/PostgreSQL server নেই; বাস্তব registry install/upgrade, stock move splits, QWeb PDF ও ORM/concurrency tests আপনার test database-এ চালাতে হবে।
