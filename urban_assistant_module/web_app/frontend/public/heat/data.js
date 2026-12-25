/* Configure real inputs; no synthetic results are supplied. */
window.HeatConfig={baselineUrl:'assets/baseline_lst.geojson',scenarioUrls:{},modelEndpoint:'/api/scenario',modelScenarioIds:['trees','cool-roofs','custom','pavement'],scenarioCatalog:[
 {id:'trees',name:{ar:'التشجير الحضري',en:'Urban trees'},hint:{ar:'الغطاء الشجري',en:'Tree cover'},icon:'trees',parameters:[
  {key:'tree_increase_pp',type:'number',label:{ar:'زيادة الغطاء الشجري',en:'Tree-cover increase'},unit:{ar:'نقطة مئوية',en:'percentage points'},
   help:{ar:'هذه زيادة في نسبة غطاء الأشجار، وليست عدد الأشجار. مثال: +10 نقاط مئوية يرفع الغطاء من 5% إلى 15% في الخلايا المؤهلة، ضمن السعة المحسوبة. قيم +3 و+6 مرجع لإعادة إنتاج الحسابات وليستا ضمانًا للتبريد. الدعم الإحصائي يُفحص لكل تشغيل.',en:'An increase in tree-cover share, not a tree count. Example: +10 percentage points changes 5% cover to 15% in eligible cells, subject to calculated capacity. +3 and +6 are reproducibility references, not guaranteed cooling. Statistical support is checked for each run.'},
   min:0,max:100,step:0.1}
 ]},
 {id:'green-roofs',name:{ar:'الأسطح الخضراء',en:'Green roofs'},hint:{ar:'غطاء نباتي على المباني',en:'Rooftop vegetation'},icon:'green',
  unavailableReason:{ar:'الآلية الأساسية لتبريد الأسطح الخضراء (تبخّر–نتح النبات) لا يمثّلها أي متنبّئ في النموذج، فلا يمكن تمثيلها في أي اتجاه. كما أن تغيّر الانعكاسية غير محدَّد: لا قيمة مرجعية متفق عليها (رُصد 0.12–0.85)، وانعكاسية السطح الحالية غير قابلة للفصل عن انعكاسية الخلية كاملة. يحتاج نموذجًا منفصلًا للحرارة الكامنة. راجع "اعرف المزيد".',en:"The main cooling mechanism for green roofs (plant evapotranspiration) has no predictor, so the model cannot represent it in either direction. The reflectance change is also indeterminate: there is no agreed green-roof albedo (measured 0.12-0.85), and the current roof's own reflectance cannot be separated from the whole-cell albedo. It needs a separate latent-heat model. See \"Learn more\"."}},
 {id:'cool-roofs',name:{ar:'الأسطح العاكسة',en:'Cool roofs'},hint:{ar:'خصائص الأسطح',en:'Surface properties'},icon:'roof',parameters:[
  {key:'roof_reflectance_pp',type:'number',label:{ar:'زيادة انعكاسية طلاء الأسطح',en:'Roof-coating reflectance increase'},unit:{ar:'نقطة انعكاسية',en:'reflectance points'},
   help:{ar:'هذه زيادة في انعكاسية طلاء الأسطح المعالَجة نفسها (ليست نسبة مساحة). القيمة المطبَّقة فعليًا قد تُحدّ عند سقف إدخال تطبيقي موثَّق (~85 نقطة) منفصل عن حد مجال بيانات النموذج — وليس هذا ادّعاءً بأنه الحد الفيزيائي لكل سطح.',en:"An increase in the reflectance of the roof coating itself (not a percentage of area). The applied value may be capped at a documented application input limit (~85 points), separate from the model's statistical data-domain limit — this is NOT a claim that every roof could physically reach exactly this limit."},
   min:0,max:100,step:0.5},
  {key:'treated_fraction_pct',type:'percent-required',label:{ar:'نسبة مساحة السطح المقدَّرة المعالَجة',en:'Share of estimated roof area treated'},unit:{ar:'%',en:'%'},
   required:true,fullOptionLabel:{ar:'معالجة كامل المساحة المقدَّرة (100%) — سيناريو افتراضي',en:'Treat all estimated roof area (100%) — hypothetical scenario'},
   help:{ar:'النسبة من مساحة السطح المقدَّرة (من بيانات الأبنية) التي تُعالَج فعليًا. مثال: 50% تعني معالجة نصف المساحة المقدَّرة فقط. لا توجد قيمة افتراضية؛ اختيار "معالجة الكل" هو سيناريو افتراضي محتمل وليس تقدير اعتماد واقعي.',en:'The share of the estimated roof area (from building-footprint data) that is actually treated. Example: 50% means only half the estimated area is treated. There is no default value; choosing "treat all" is a hypothetical scenario, not a realistic adoption estimate.'},
   min:0,max:100,step:1},
  {key:'prioritize_hottest_20pct',type:'checkbox',label:{ar:'إعطاء الأولوية لأحرّ 20% من منطقة الدراسة',en:'Prioritise the hottest 20% of the study area'},default:false,
   help:{ar:'اختياري. عند التفعيل، يُحسب العتبة من خط الأساس المصحَّح الثابت لكامل منطقة الدراسة، وليس ضمن التحديد فقط. الخلايا الأبرد ليست "غير صالحة فيزيائيًا" لمجرد استبعادها بهذا الفلتر الاختياري.',en:'Optional. When enabled, the threshold is computed from the fixed corrected baseline over the FULL study area, not recomputed within your selection. Cooler cells are not "physically unsuitable" merely for being excluded by this optional filter.'}},
  {key:'data_mode',type:'select',label:{ar:'وضع بيانات الأسطح',en:'Roof-data mode'},default:'standard',
   options:[
    {value:'standard',label:{ar:'قياسي — بيانات مقاسة فقط',en:'Standard — measured data only'}},
    {value:'exploratory',label:{ar:'استكشافي — مع تعويض تقديري للخلايا غير المغطاة',en:'Exploratory — with estimated fallback for uncovered cells'}}
   ],
   help:{ar:'القياسي يستبعد أي خلية تفتقر لبيانات أبنية كاملة المصدر (لا تعويض صامت). الاستكشافي يملأ الخلايا غير المغطاة بتقدير أدبي موثَّق (0.35 × نسبة المساحة المبنية)، مع تمييز كل خلية استُخدم فيها هذا التعويض في الخريطة والتصدير.',en:'Standard excludes any cell lacking full-source building-footprint data (no silent fallback). Exploratory fills uncovered cells with a documented literature estimate (0.35 x built-up fraction), flagging every cell where that fallback was used on the map and in exports.'}}
 ]},
 {id:'pavement',name:{ar:'الرصف العاكس (استكشافي)',en:'Reflective pavement (exploratory)'},hint:{ar:'رفع انعكاسية سطح الطرق',en:'Raise road-surface reflectance'},icon:'paving',exploratory:true,
  exploratoryReason:{ar:'مساحة الرصف مُقدَّرة عن بُعد من تصنيف الأقمار الصناعية (GHS-BUILT-C)، وليست مساحة مقاسة ميدانيًا — تحقَّق إحصائيًا من أنها تفسّر تغيّرًا حقيقيًا في انعكاسية الخلايا، لكنها تُخفق غالبًا في رصد الرصف حتى في الأحياء الكثيفة البناء (48% من مساحة عيّنة من الخلايا شديدة البناء صُنِّفت "غطاء نباتي" لا رصفًا)، فالخلايا المؤهَّلة (نحو 11% من المدينة) غير ممثِّلة للشوارع السكنية الضيقة. هذا تدخل استكشافي منفصل تمامًا عن "الرصف المنفذ" (غير متاح، آلية مختلفة تمامًا). راجع "اعرف المزيد".',en:'Pavement area is a remotely-sensed satellite classification (GHS-BUILT-C), not a field measurement -- statistically shown to explain real variance in cell reflectance, but it frequently fails to detect pavement even in densely built neighborhoods (48% of a sample of densely-built cells was classified as "vegetation" rather than pavement), so eligible cells (about 11% of the city) are not representative of the narrow residential street network. This is an exploratory intervention, entirely separate from "permeable paving" (unavailable, a different mechanism). See "Learn more".'},
  parameters:[
  {key:'pavement_reflectance_pp',type:'number',label:{ar:'زيادة انعكاسية طلاء الرصف',en:'Pavement-coating reflectance increase'},unit:{ar:'نقطة انعكاسية',en:'reflectance points'},
   help:{ar:'زيادة في انعكاسية طلاء الرصف المعالَج نفسه (ليست نسبة مساحة). القيمة المطبَّقة فعليًا قد تُحدّ عند سقف إدخال تطبيقي أكثر تحفظًا من الأسطح العاكسة (~40 نقطة، طلاءات الرصف لا إعادة بناء كاملة بخرسانة عاكسة).',en:"An increase in the reflectance of the treated pavement coating itself (not a percentage of area). The applied value may be capped at a more conservative application limit than cool roofs (~40 points -- pavement COATINGS, not full reflective-concrete reconstruction)."},
   min:0,max:100,step:0.5},
  {key:'treated_fraction_pct',type:'percent-required',label:{ar:'نسبة مساحة الرصف المقدَّرة المعالَجة',en:'Share of estimated pavement area treated'},unit:{ar:'%',en:'%'},
   required:true,fullOptionLabel:{ar:'معالجة كامل المساحة المقدَّرة (100%) — سيناريو افتراضي',en:'Treat all estimated pavement area (100%) — hypothetical scenario'},
   help:{ar:'النسبة من مساحة الرصف المقدَّرة (من تصنيف الأقمار الصناعية) التي تُعالَج فعليًا. لا توجد قيمة افتراضية؛ اختيار "معالجة الكل" هو سيناريو افتراضي محتمل وليس تقدير اعتماد واقعي.',en:'The share of the estimated pavement area (from satellite classification) that is actually treated. There is no default value; choosing "treat all" is a hypothetical scenario, not a realistic adoption estimate.'},
   min:0,max:100,step:1},
  {key:'prioritize_hottest_20pct',type:'checkbox',label:{ar:'إعطاء الأولوية لأحرّ 20% من منطقة الدراسة',en:'Prioritise the hottest 20% of the study area'},default:false,
   help:{ar:'اختياري. نفس اصطلاح أحرّ 20% المستخدم في الأسطح العاكسة.',en:'Optional. Same hottest-20% convention used for cool roofs.'}}
 ]},
 {id:'rain-gardens',name:{ar:'حدائق المطر',en:'Rain gardens'},hint:{ar:'نباتات وإدارة الجريان',en:'Planting & runoff'},icon:'rain',
  unavailableReason:{ar:'آلية التبريد الفعلية (تسرّب المياه وتبخّرها) لا يمثّلها أي من متنبئات هذا النموذج. استخدام الغطاء الشجري كبديل عنها يَنسب أثرًا مائيًا لزيادة أشجار وهميّة، وهو ما يمنعه هذا المشروع صراحة.',en:"This intervention's real cooling pathway (water infiltration and evaporation) has no representation among this model's predictors. Using tree cover as a stand-in would attribute a water-based effect to a fictitious increase in trees, which this project explicitly does not allow."}},
 {id:'permeable-paving',name:{ar:'الرصف المنفذ',en:'Permeable paving'},hint:{ar:'بدائل الرصف',en:'Paving alternatives'},icon:'paving',
  unavailableReason:{ar:'أدلة متقاربة من عدة قياسات ميدانية تُظهر أن الرصف المنفذ في الظروف الجافة (قبل الري) أسخن بنحو 5–10 °م من الرصف العادي — وهي ظروف صيف عمّان الذي تمثّله بيانات النموذج. البديل القابل للتنفيذ هو "الرصف العاكس" (رفع انعكاسية السطح) بنفس مسار الأسطح العاكسة المُتحقَّق منه؛ وقد أكّد اختبار تجريبي (2026-10-29) أن جانب النموذج سليم، لكنه محجوب على التحقّق من طبقة مساحة الرصف. راجع "اعرف المزيد".',en:'Convergent field measurements show permeable pavement runs ~5-10°C WARMER than standard pavement under dry conditions (before irrigation) -- conditions matching Amman\'s summer, which the model\'s baseline represents. The implementable alternative is "reflective pavement" (raising surface albedo) via the same validated cool-roof pathway; a 2026-10-29 pilot confirmed the model side works, but it is blocked on validating a per-cell pavement-area layer. See "Learn more".'}},
 {id:'custom',name:{ar:'سيناريو مجمَّع: تشجير حضري + أسطح عاكسة',en:'Combined scenario: urban greening + cool roofs'},hint:{ar:'فعّل مكوّنًا واحدًا أو كليهما معًا',en:'Enable one or both components together'},icon:'custom',parameters:[
  {key:'enable_tree',type:'checkbox',label:{ar:'تضمين التشجير الحضري',en:'Include urban greening'},default:false,
   help:{ar:'يفعّل مكوّن زيادة الغطاء الشجري أدناه بنفس أهلية وقدرة سيناريو "التشجير الحضري" المستقل تمامًا.',en:'Enables the tree-cover component below, using exactly the same eligibility and capacity rules as the standalone "Urban trees" scenario.'}},
  {key:'tree_increase_pp',type:'number',label:{ar:'زيادة الغطاء الشجري',en:'Tree-cover increase'},unit:{ar:'نقطة مئوية',en:'percentage points'},
   help:{ar:'مطلوبة فقط إذا فعّلت "تضمين التشجير الحضري" أعلاه. لا قيمة افتراضية.',en:'Required only if "Include urban greening" above is enabled. No default value.'},
   min:0,max:100,step:0.1},
  {key:'enable_roof',type:'checkbox',label:{ar:'تضمين الأسطح العاكسة',en:'Include cool roofs'},default:false,
   help:{ar:'يفعّل مكوّن الأسطح العاكسة أدناه بنفس أهلية ومصادر بيانات سيناريو "الأسطح العاكسة" المستقل تمامًا.',en:'Enables the cool-roof component below, using exactly the same eligibility rules and data sources as the standalone "Cool roofs" scenario.'}},
  {key:'roof_reflectance_pp',type:'number',label:{ar:'زيادة انعكاسية طلاء الأسطح',en:'Roof-coating reflectance increase'},unit:{ar:'نقطة انعكاسية',en:'reflectance points'},
   help:{ar:'مطلوبة فقط إذا فعّلت "تضمين الأسطح العاكسة" أعلاه. لا قيمة افتراضية. القيمة المطبَّقة فعليًا قد تُحدّ عند سقف إدخال تطبيقي موثَّق (~85 نقطة).',en:'Required only if "Include cool roofs" above is enabled. No default value. The applied value may be capped at a documented application input limit (~85 points).'},
   min:0,max:100,step:0.5},
  {key:'treated_fraction_pct',type:'percent-required',label:{ar:'نسبة مساحة السطح المقدَّرة المعالَجة',en:'Share of estimated roof area treated'},unit:{ar:'%',en:'%'},
   required:true,fullOptionLabel:{ar:'معالجة كامل المساحة المقدَّرة (100%) — سيناريو افتراضي',en:'Treat all estimated roof area (100%) — hypothetical scenario'},
   help:{ar:'مطلوبة فقط إذا فعّلت "تضمين الأسطح العاكسة". النسبة من مساحة السطح المقدَّرة (من بيانات الأبنية) التي تُعالَج فعليًا. لا توجد قيمة افتراضية؛ اختيار "معالجة الكل" هو سيناريو افتراضي محتمل وليس تقدير اعتماد واقعي.',en:'Required only if "Include cool roofs" is enabled. The share of the estimated roof area (from building-footprint data) that is actually treated. There is no default value; choosing "treat all" is a hypothetical scenario, not a realistic adoption estimate.'},
   min:0,max:100,step:1},
  {key:'data_mode',type:'select',label:{ar:'وضع بيانات الأسطح',en:'Roof-data mode'},default:'standard',
   options:[
    {value:'standard',label:{ar:'قياسي — بيانات مقاسة فقط',en:'Standard — measured data only'}},
    {value:'exploratory',label:{ar:'استكشافي — مع تعويض تقديري للخلايا غير المغطاة',en:'Exploratory — with estimated fallback for uncovered cells'}}
   ],
   help:{ar:'ذو أثر فقط عند تفعيل مكوّن الأسطح العاكسة.',en:'Only has an effect when the cool-roofs component is enabled.'}},
  {key:'prioritize_hottest_20pct',type:'checkbox',label:{ar:'إعطاء الأولوية لأحرّ 20% من منطقة الدراسة (للأسطح العاكسة)',en:'Prioritise the hottest 20% of the study area (cool roofs)'},default:false,
   help:{ar:'اختياري، وذو أثر فقط على مكوّن الأسطح العاكسة. لا يؤثر في مكوّن التشجير (الذي له أصلًا شرط أحرّ 20% ثابتًا ضمن قواعد أهليته).',en:'Optional, and only affects the cool-roofs component. Does not affect the greening component (which already has a fixed hottest-20% rule built into its own eligibility).'}}
 ]}
]};
window.HeatAdapter={
 async fetchGeoJSON(url){const r=await fetch(url,{headers:{Accept:'application/geo+json, application/json'}});if(!r.ok)throw Error(`HTTP ${r.status}`);return r.json();},
 async baseline(){return HeatConfig.baselineUrl?this.fetchGeoJSON(HeatConfig.baselineUrl):null;},
 async scenario(id,plan){if(HeatConfig.modelEndpoint){const r=await fetch(HeatConfig.modelEndpoint,{method:'POST',headers:{'Content-Type':'application/json',Accept:'application/geo+json'},body:JSON.stringify(plan)});if(!r.ok){let detail='';try{detail=(await r.json())?.detail||'';}catch{}throw Error(detail||`HTTP ${r.status}`);}return r.json();}const url=HeatConfig.scenarioUrls[id];if(!url)throw Error('No scenario source configured');return this.fetchGeoJSON(url);}
};
