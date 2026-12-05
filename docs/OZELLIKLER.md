# Freeniture — ayrıntılı özellikler

**[English](FEATURES.md)** · [README](../README.md) · [Başlangıç kılavuzu](KILAVUZ.md) · [Komutlar](API.md)

Freeniture'ın yaptığı her şey, ayrıntısıyla. İlk kez mi kullanıyorsunuz? Resimli [başlangıç kılavuzu](KILAVUZ.md) ilk
dolabınızı adım adım gösterir; bu sayfa başvuru içindir.

## Kimin için

Mobilya yapan herkes için: ilk rafını yapan amatör, mutfak fiyatlayan küçük atölye, delikleri CNC'ye
gönderen fabrika, 32 mm sistemini anlatan öğretmen. Panel numaralı adımlarda sade sorular sorar;
uzman kullanıcı yine her ölçüye, gerçek FreeCAD modeline ve standart dosya biçimlerine ulaşır.

## Neler yapar

- **Gövde**: yanlar, alt/üst tabla, arkalık, eşit aralıklı raflar; dolap **baza**, **ayarlı
  ayaklar** (60–250 mm, geniş dolapta ortada da ayak) veya **ayar ayakları** (8–40 mm, M8 burç
  deliğiyle) üzerinde durur.
- **Kapaklar** (1–6 adet, kapak boşluğu ve menteşe yönü) ve **çekmeceler** (eşit bölünmüş ön yüz veya sabit
  klapa yüksekliği, kapakların altında ya da üstünde; ray boşluklu çekmece kutusu ve iç derinliğe
  sığan en uzun standart ray).
- **Raf ve dikme girintisi**: *3. Raf ve dikmeler* adımında "Raf girintisi var" bütün rafları önden içeri
  alır (5 mm adımlarla; istenen değer yazılabilir); *Bu parça* tek bir rafı ya da bir ara dikmeyi yan tablaların
  önünden içeri alır, "Rafları eşitle" işaretliyse dikmenin iki yanındaki raflar da onunla içeri girer (menteşe ya da
  çekmece rayı taşıyan dikme önde kalır; sabit raflar bağlandıkları dikmenin önüne çıkmaz). Ön pim sırası raf ya da
  dikmeyle birlikte geriye kayar (ön kenarın her zaman 32 mm arkasında). Yeni dolapta raflar yan tablalarla aynı
  hizadadır, üst tabla yanların üstüne bindirilir (*Üst tabla*: üstünde ya da arasında) ve baza girintisi 20 mm'dir;
  eski sürümlerle yapılmış dolaplar 5 mm raf geri çekmesini ve yanların arasındaki üst tablayı korur.
- **Tek tek boşluklara kapak**: kapak sayısı 0 iken her bölmenin raflar arasındaki her boşluğu, raf ve dikmeler
  penceresinin **Kapak ve çekmeceler** sekmesinde bir alandır (*4. Kapak ve çekmeceler* adımında **▦ Kapak ve
  çekmeceler…**). Bir boşluğa tıklayın (daha fazlası için Ctrl+tık), sonra hepsine tek kapak
  (bir sütun boşluk, yan yana bölmeler ya da bir blok boyunca birleşik) ya da her birine kapak ekleyin veya kapakları
  birleştirin, ayırın, kaldırın. Seçili kapak **gömme ya da yüzeyde** olur (önünü kapattığı raf veya dikme kapak
  kalınlığı kadar içeride olmalı) ve **solda, sağda, üstte ya da altta** menteşelenir; üst ve alt (yukarı/aşağı
  açılır) yalnız o kenar boyunca sabit bir levha varsa (üst tabla, alt tabla, ara tabla, sabit raf). Menteşe kenara göre
  seçilir: gövde kenarı üstünde düz, sonraki kapakla ortak levha üstünde (aynı dikmede iki kapak) yarım deve boynu,
  gömmede tam deve boynu; hırdavat listesi her birini ayrı yazar. Böyle bir kapağın arkasındaki çekmece geride
  durur.
- **Her parçaya kanal, lamba ve delik**: *Bu parça* ▸ *İşlemler* her levhaya kanal (seçilen kenardan uzaklığı,
  genişliği, derinliği, tam boy ya da başlangıç–uzunluk), kenar boyunca lamba ya da delik (tek ya da aralıklı sıra,
  yüzde ya da kenara) ekler. A/B yüzleri ve L1/L2 (uzun), S1/S2 (kısa) kenarları dolabın diliyle adlandırılır ("Ön
  kenar", "Sağ yüz (iç)"). Bir bağlantı deliğine (Minifix, kavela, menteşe tabanı, raf pimi) denk gelen ya da levhadan
  taşan işlem nedeniyle reddedilir; işlemler 3B modelde, delik planında ve CNC dosyalarında açılır. **Şablonlar**: bir
  parçanın işlemlerini bir adla saklayın ve başka parçalara uygulayın (``part_operations``).
- **Raflar arasındaki çekmeceler**: klapaları boşluğun içinde ya da yan tablalara bindirilmiş (dolap ya da bölme
  genişliğinde; kapakların arkasında her zaman içeride), derinlikleri (sığan ray boyları) ve tabanları çakma, kanallı
  (10 mm yukarıda) ya da lambalı; dolap formunda, bağlı parça tıklama kutusunda ("＋ Bu boşluğa çekmece") ve tek bir
  çekmece için *Bu parça*'da. Kanallar delik planında ve CNC dosyalarındadır.
- **Ara dikmeler ve bölmeler**: en çok 4 ara dikme iç hacmi eşit ya da verilen genişlikte bölmelere
  ayırır (son bölme kalanı alır). Her bölmeye aynı kapaklar (0–2) gelir; çekmeceler her bölmeye ya da
  yalnız işaretlenen bölmelere gelir, diğer bölmelerde raflar ve kapaklar kalır; raflar her bölmede
  aynı ya da bölmeye göre farklı olabilir. Ara dikmeler alt ve üst tablaya yanlar gibi
  bağlanır ve 32 mm sistemine göre delinir; iki yüzde aynı yükseklikteki pim delikleri boydan boya
  delinir, iki yüzdeki bağlantı, ray vidası ve menteşe tabanları kaydırılır; levhanın içinde
  birbirine değmez.
- **Köşe dolapları**: **L köşe** (iki kol; kenar kenara kavelalanan dikdörtgen tablalardan yapılır,
  her rafın arka köşesinin altında çıta olur, menteşe tabanları delinmiş bir çift katlanır kapakla
  kapanır) ve **kör köşe** (bir ucu diğer sıranın arkasında kalır, kör panelle kapanır; diğer sıranın
  kapak hizasında köşe dolgusu olur; kapak köşenin tersine açılır). Köşesi sağda olan dolaptan sonra
  yeni dolaplar diğer duvar boyunca, döndürülmüş olarak dizilir (U'da iki kez döner); köşesi solda
  olan dolapta "diğer duvar boyunca" seçilince dolaplar köşeden başlayarak o duvara dizilir. Hem alt
  hem üst sıra döner.
- **Arkalık ve açık modüller**: arkalık arkaya vidalanır, arka kenardan 18 mm içeride açılan
  **kanala geçer** (kanal delik planında, CNC dosyalarında ve 3B deliklerde yer alır) ya da **açık**
  bırakılır; o zaman her bölmenin üstünde bir kuşak olur. Açık raflar ve uç modüller kapaksızdır.
- **Dolgular**: solda veya sağda duvara, üstte tavana kadar kapak hizasında dolgu parçaları; her
  biri dolabın içinden vidalanan bir çıtaya yapıştırılır.
- **Tezgâh**: bu seçeneği açık olan, yan yana duran bütün alt dolapları tek tezgâh kaplar; köşede de
  döner (alın birleşimli). Kalınlık, taşma ve malzeme seçilir; tezgâh 3B modelde ve STEP dosyasında
  gerçek bir parçadır, kesim listesinde, levha planında (tezgâh boylarına göre) ve maliyette yer alır.
  **Eviye ve ocak delikleri** (yaygın ölçüler ya da kendi ölçünüz, ortalı ya da konumu verilmiş) 3B
  tezgâha oyulur. Tezgâh boyundan (4080 mm) uzun dolap sırası, kesiğin yanına değil, bir dolap yanı ya da ara
  dikmesi üstünde birleştirilerek bölünür; birleştirme cıvataları sayılır, her birleşim listelenir.
- **Kapak bindirmesi**: kapak ve klapalar için **tam bindirme**, **yarım bindirme** veya **gömme**.
  Gömme kapaklar gövdenin içinde, ön yüzle aynı hizada durur; raflar, ara tabla ve çekmece kutuları
  geri çekilir, menteşe tabanı ve raylar buna göre delinir.
- **Kapak tipi**: **düz** veya **çerçeveli (shaker)**: iki dikme, iki kayıt ve kanalda yüzen orta panel; kesim
  listesinde her parça gerçek kesim ölçüsüyle ayrı satırdır. **Profil birleşimi**: düz (kayıtlar tam boy dikmelerin
  arasında, her uçta iki Ø8 kavelayla) ya da gönye (dördü de tam boy, köşelerde 45° kesik, 3B'de de); çerçeveli ya da
  camlı bir kapak *Bu parça*'da kendi profil enini ve birleşimini de alır.
- **Menteşeler**: 95°, 110° veya 165° (geniş açı). Kol tipi (düz, yarım kıvrık, gömme) bindirmeden
  gelir, açı kap deliğinin kenara uzaklığını belirler; çerçeveli kapakta dikmeye delinir.
- **Kulplar**: **çubuk kulp** (32 mm katı aralık), **düğme kulp**, alüminyum **profil kulp**
  (deliksiz; kapak profil kadar kısalır) veya **bas-aç** (32 mm hattında mekanizma, yaysız menteşe,
  çekmece raylarında bas-aç ünitesi). Kulp, profil, bas-aç ve ayaklar modelde ve STEP dosyasında
  gerçek 3B katılardır; çizimlerde görünür, aksesuar listesinde sayılır.
- **Parçaya özel ayarlar**: kurallardan sonra tek tek parçalar farklı yapılabilir ve dolap bunu parçanın
  kimliğiyle hatırlar: 32 mm'lik pim sırasında kaydırılan, pim yerine sabitlenen ya da hiç konmayan raf; öbür
  yandan menteşelenen, çerçeveli, ortası cam (camcıdan) ya da hiç konmayan kapak; bir kapakta ya da klapada başka
  kulp, kulpsuz ya da daha yukarıda/aşağıda kulp; bir levhada başka malzeme, bant ya da desen yönü. Delikler, kesim
  listesi, etiketler, aksesuar, maliyet, çizimler, CNC dosyaları ve STEP bunu izler; hiçbir üretim numarası
  değişmez. Olmayacak bir ayar nedeniyle birlikte reddedilir (çekmeceye çarpan raf, arkasında yan olmayan
  menteşe, klapadan taşan kulp); sonraki bir değişiklikle parçası kalkan ayar silinmez, parça geri gelince
  yine uygulanır. Panel seçili dolabın ayarlarını **Kurala dön** düğmesiyle listeler (her biri tek Geri al adımı).
  Ara dikmeli dolapta her bölme kendi raflarını, kapaklarını ve çekmecelerini numaralar (`door_b2_1`); bir
  bölmedeki değişiklik başka bölmenin parçalarının adını değiştirmez.
- **Tıkla ve değiştir ("Bu parça")**: 3B görünümde ya da ağaçta bir rafa, kapağa, kulba ya da levhaya tıklayın
  (ya da **Parça seç**): panel o parçada neyin değişebileceğini sade sözlerle ve büyük düğmelerle gösterir:
  32 mm'lik pim sırasında **▲ Bir delik yukarı** / **▼ Bir delik aşağı**, *pimli* ya da *sabit*, *bu rafı koyma*;
  menteşe solda ya da sağda, düz, çerçeveli ya da camlı kapak (kendi profil eni, düz ya da gönye birleşimiyle); çubuk, düğme ya da kulpsuz ve **▲ 10 mm yukarı**;
  malzeme, kenar bandı ve desen. Uzmanlar tam değeri yazar (Tab sonraki alana geçer, Enter uygular). Her ayarın
  altında kuralın değeri yazar, **Kurala dön** özel ayarı kaldırır. Aynı türden birkaç parçayı Ctrl+tık ile seçin
  (bir bölmenin bütün rafları, üç kapak): birlikte değişirler; her basış tek Geri al adımıdır, olmayacak bir
  değişiklik nedeniyle reddedilir. Değiştirilen parçalar tanınır: 3B'de turuncu kenar çizgisi (kapatılabilir),
  ağaçta ✎, kesim listesinde ve raporda ✎ sütunu, çizimlerde işaret ve açıklaması. FreeCAD'in kendisinde
  taşınan ya da malzemesi değiştirilen bir parça parçaya özel ayar olarak önerilir (**Bu, parçaya özel ayar
  olarak kalsın mı?**) ya da tek adımda kurala göre geri konur.
- **Proje**: bir FreeCAD belgesinde birden çok dolap; alt ve üst dolap sıraları kendiliğinden yan
  yana dizilir ve köşe dolabında döner; ad, X/Y/Z konum, 0/90/180/270° dönüş; kopyala, sil;
  FreeCAD'in kendi Geri al/Yinele'si.
- **Şablonlar**: boş gövde (raflı ya da rafsız); mutfak alt, çekmeceli (3 ya da 4 çekmece), kapak+çekmece ve üst
  dolap; L ve kör köşe alt ve üst dolapları; kitaplık (çekmeceli ve kapaklı da), gardırop, sürgü kapaklı gardırop,
  komodin, şifonyer, TV ünitesi ve duvar rafı; çalışma masası, yemek masaları (levha ayaklı ya da ayaklı), bank ve
  çift kişilik yatak.
- **Bağlantı ve delikler**: Minifix + kavela, konfirmat, kavela + tutkal veya 15° cep vidası.
  Hareketli raflar 32 mm sisteminde pimlenir ve yerine girecek ölçüde kesilir: her yandan 1 mm kısa, ön kenardan 5 mm
  içeride (kapak kulplarının vida başları önünden geçer) ve arkalıktan 5 mm kısa; sabit raflar bağlantı ve tam iç ölçü
  alır. Her rafın pimleri ve ayar delikleri 37 mm hattında, o rafın çevresinde 32 mm arayla dizilir; farklı rafların
  sıraları ve menteşe tabanları tek bir kesintisiz ızgara değildir (sıra delik makinesi her raf için ayarlanır).
  Menteşeler gövde önü ile taban hattı arasındaki her levhadan kaçar (evye altında ön kayıt orada dik durur), kapak
  kulpları da vida başlarını kapağın arkasındaki sabit bir levhanın ön kenarından uzak tutar (o kaydın altına iner).
  Tüm delikler (menteşe kabı
  ve tabanı, raf pimi, bağlantı elemanları, ray kılavuz delikleri, çekmece kutusu ve klapa vidaları, kulp,
  bas-aç tabanı, ayar ayağı burcu)
  tek bir delik modelinden üretilir; çizim, liste ve CNC dosyaları hep tutarlıdır. Çakışma, sığ delik
  ve ince levha uyarılır; çakışan raf pimi 32 mm kaydırılır. Delikler 3B modele de oyulabilir.
- **Çıktılar**: kesim listesi (bitmiş ve kesim ölçüsü, kenar bandı, desen yönü) CSV; testere payı ve
  kenar traşlamalı giyotin levha planı; aksesuar adetleri; kendi fiyatlarınızla maliyet; gerçek ölçekli
  A4 teknik çizim PDF; delik planı PDF; CNC için panel yüzü başına DXF (katman adında çap ve derinlik)
  ve delik listesi CSV; üretim raporu PDF; STEP; FCStd.
- **Yazarken kontroller**: raf sehimi (bölme bölme), geniş/uzun kapak, dar raf aralığı, levhaya
  sığmayan parça, devrilme riski, yamulabilecek yüksek arkalıksız dolap, yüksek dolapta tezgâh.
- **Herkes için**: büyük − / + düğmeleri (atölye adımlarıyla), fare tekerleği hiçbir değeri
  değiştirmez, alanlar yalnız gerektiğinde görünür, sarı kutu bulunduğunuz alanı açıklar, hataya
  düşüren seçimler baştan engellenir. **Sade arayüz** FreeCAD'in uzman panellerini gizler; tek
  tıkla geri gelir.
- **Mutfaklar**: odanın duvarları, pencereleri, kapıları ve kolonları, duvarı izleyen dolap sıraları, boşlukta
  ya da cihaz dolabında cihazlar, düzeltmesini söyleyen mutfak kontrolleri (bkz. *Mutfak: oda ve cihazlar*).
- **Diller**: Türkçe ve İngilizce. Freeniture FreeCAD'in dilini izler; araç çubuğundan değiştirilebilir.

## Üretim çıktıları

Ana çıktılar açık ve belgelenmiş biçimler kullanır (CSV, JSON, DXF, G-kodu, SVG, PDF, STEP ve
FreeCAD'in kendi TechDraw sayfaları). Bir makine üreticisinin kendi program biçimi de
**deneysel** çıktı olarak yazılır: Homag makineleri için woodWOP MPR; gerçek bir makinede denenene kadar
"Deneysel — makinede denenmeden üretime vermeyin" diye işaretlidir.

- **Parça kimlikleri**: üretilen her parça `M1-D3-07` gibi kısa bir kimlik alır: proje kodu
  (**Üretim** sekmesinde yazılır ve proje dosyasında saklanır; değiştirene kadar `M1`), dolap (`D3`)
  ya da bağlı parça (`B1`) numarası ve sabit bir tablodan parça numarası (`01` sol yan, `05` arkalık,
  `1nn` nn. raf, `1bnn` b. bölmenin nn. rafı, `5nn` nn. kapak, `6nn` çekmece klapası…, bkz. `mobilya/domain/production.py`).
  Başka dolaplar eklense, silinse ya da adı değişse de kimlik değişmez. Yeni dolap ya da parça
  numarasını proje dosyasında tutulan ve hiç geri gitmeyen bir sayaçtan alır; silinen bir dolabın
  numarası (etiketleri hâlâ atölyede olabilir) bir daha verilmez, kopyalar yeni numara alır, eski
  dosyalar numaralarını korur. Aynı kimlik kesim listesinde, etiketlerde, CNC dosya adlarında, delik
  listesinde, delik planında ve çizimlerde yazar.
- **Kesim listesi CSV biçimleri** (Kesim listesi sekmesi, hatırlanır): *genel* (tüm sütunlar, sonda
  yeni `part_id` sütunu), *ebatlama optimizasyonu* (`Length,Width,Quantity,Material,Thickness,Label,
  Grain,CanRotate,EdgeL1,EdgeL2,EdgeW1,EdgeW2,…`; kesim ölçüleri, virgül ayraç, ondalık nokta) ve
  *Excel* (başlıklar sizin dilinizde, ondalık virgül ve noktalı virgül).
- **Bantlama listesi** (Üretim sekmesi): her parçanın hangi kenarları bantlanır (L1 ön uzun kenar,
  L2 diğer uzun kenar, W1/W2 uçlar), bant türü ve kalınlığı, bant türü başına metre (uç kesimi için
  +%10); CSV olarak kaydedilir.
- **Etiketler** (Üretim sekmesi): A4 3 × 8, 2 × 7, 3 × 7 ya da kendi ızgaranızda etiket sayfaları
  veya 100 × 50 ve 80 × 40 mm rulo etiketler, PDF olarak. Her etikette kimlik, parça adı, dolap ve
  proje, bitmiş ölçü, malzeme ve kalınlık, bantlama şeması, desen yönü oku, delik sayısı, kimliğin
  Code 128 barkodu, `kimlik;proje` QR kodu ve isteğe bağlı firma adı ve logosu vardır. Tüm parçalar,
  formdaki dolap ya da tek malzeme seçilebilir; kısmen kullanılmış sayfada
  istenen etiketten başlanır. **Etiket alanları…** etikette hangi satırların, hangi sırada (▲ ▼) ve
  hangi boyda yazacağını, barkod, QR kod, bant çizimi ve firmanın olup olmayacağını seçer; üç hazır
  düzen (standart, büyük kimlik ve ölçü, sade) ve canlı önizleme vardır; düzeniniz saklanır.
  **Alanları serbest yerleştir** etiketi bir çizim tahtasına çevirir: bir alanı taşımak için
  sürükleyin, boyutlamak için sağ alt köşesinden çekin (1 mm ızgaraya oturur; 0,5 / 2 mm ya da kapalı
  da olur) veya X, Y, genişlik ve yüksekliğini mm olarak yazın; her alan bulunduğu yerden başlar,
  barkod ya da QR kod okunamayacak kadar küçülürse veya taşınan alanlar üst üste binerse Freeniture
  uyarır. Barkod ve QR kodlayıcılar düz Python'dur ve yayımlanmış referans örneklerle test edilir.
- **CNC** (Delikler sekmesi): delikli her yüz için **DXF** (artık tezgâh kesimleri üstten, birleşim
  cıvata cepleri alttan da), 3 eksen routerlar için **G-kodu** (GRBL, LinuxCNC/Mach ya da ISO FANUC
  tarzı: her programda `%` ve bir O numarası, her sayıda ondalık nokta, `T… M06` ile `G43 Z… H…`,
  milisaniye bekleme; ISO 6983-1 ve FANUC 0i kılavuzlarına göre) ve
  her yüzün takım yollarıyla **SVG önizlemesi**. **Makine profili…** sıfır köşesini, aynalamayı,
  uzun kenarı X'e çevirmeyi, birimi (mm/inç), katman adlarını, kontrol ünitesini, güvenli yüksekliği,
  devir ve ilerlemeli takım tablosunu, malzemeye göre ilerlemeyi ve isteğe bağlı, köprülü dış hat
  kesimini (kesim ölçüsünde) ayarlar. Her G-kodu programı yazılmadan önce benzetilip denetlenir:
  dış hat kesimi dışında panel dışına hareket yok, boydan boya delik ve kesimler dışında levhadan
  derin kesim yok, güvenli yüksekliğin altında hızlı hareket yok. **Her programı önce makinenizde
  boşta deneyin.** Varsayılan profil ve yalnız DXF ile dosyalar öncekiyle aynıdır (adlarının başında
  artık parça kimliği var). Her program her takımı bir kez takar (önce matkaplar, dış hat frezesi en
  son) ve delikleri kısa bir yolla gezer; panel ve README takım değişimi sayısını, gruplamanın kaç
  değişim kazandırdığını ve tahmini makine süresini gösterir (boşta hız ve takım değişim süresi makine
  profilinde).
- **Levha programları** (Delikler sekmesi, seçenek): levha planındaki her levhaya tek bağlamada
  delen ve kesen bir program: levhadaki parçaların tüm delik, kanal ve kesikleri, sonra her parça
  freze dışında kalacak şekilde kesilir, önce küçükler, en büyüğü en son; parçaları **köprüler** ya da
  son geçişte kesilen bir **alt zar** tutar (vakumlu tabla) (Makine profili ▸ Levhalar). Testere
  planı parçalar arasında freze çapından az boşluk bırakıyorsa router levhaları o boşlukla yeniden
  yerleştirilir. Her program levha kimliğini (`M1-SH01`), parçaları kimlikleriyle ve başka yerde
  yapılacak işleri (öbür yüz, kenar delikleri, cep vidaları) yazar ve benzetilip denetlenir: levha
  dışına çıkış yok, başka parçaya giren takım yok, her parça köprüleri dışında tamamen ayrılır, kendi
  işleri bittikten sonra. Her levhaya bir SVG resmi ve **sheets.pdf** (levha başına bir sayfa: barkod
  ve QR ile kimlik, kesim sırasıyla numaralı parçalar, parça listesi) yazılır. Makine profili ▸
  Levhalar ▸ *Router levhalarını yerleştir: serbest* router levhalarını testere kesimine bağlı
  kalmadan yerleştirir (küçük parçalar büyüklerin arasındaki boşluklara, aynı levhadan parçalar sığarsa
  tezgâhın eviye ya da ocak kesiminin içine: bunlar kesimden önce kesilir); her yerleşim, hiçbir iki
  parça router aralığından yakın olmasın diye denetlenir. Rapordaki levha planı testere kesimleriyle
  kalır.
- **İkinci yüzler** (Delikler sekmesi, levha programlarıyla): iki büyük yüzünde de işi olan parça,
  altta kalan yüz için ikinci bir program alır. Levha programından sonra parçayı profildeki makine
  ekseni etrafında çevirin (*X etrafında*: ön kenar arkaya gider; *Y etrafında*: sol kenar sağa
  gider), sıfır köşesini dayamalara yaslayıp çalıştırın: delikler delik planında yazan yere gelir,
  parça ters çevrilmiştir, asla aynalanmaz (her parça için denetlenir). Levha sayfası ve README her
  parçanın ikinci programını yazar; birleşen tezgâhların altındaki cıvata cepleri de ikinci yüzdür.
- **Kenar programları** (Delikler sekmesi, seçenek): panel kenarlarındaki delikler (kavela, minifix
  pimi, konfirmat kılavuz deliği) için **dik bağlama** G-kodu: X boyunca bir dayama cetveli ve sol
  ucunda boy dayaması; panel delinecek kenarı üstte kalacak şekilde dik durur; X0 = dayama, Y0 =
  cetvel, Z0 = kenarın üstü. Her program cetvele yaslanacak yüzü ve dayamaya gelecek ucu yazar
  (Makine profili ▸ Dik bağlama, tablaya sabit bir bağlamanın yerini girer). Böyle bir bağlama yoksa
  yatay delme ünitesi kullanın (aşağıda): kenarın DXF'i ve holes.csv eskisi gibi kalır.
- **Yatay delme** (Delikler sekmesi, seçenek): **yatay delme ünitesi** olan router için kenar deliği
  olan her panele bir program (X ya da Y boyunca yatan matkaplar; Makine profili ▸ Yatay ünite:
  matkaplar, çapları, devir, ilerleme, uzanma ve yönleri, deliğin kenarın ne kadar dışından
  başlayacağı ve ünitenin matkabın ne kadar altına uzandığı). Panel kendi yüz programındaki gibi aynı
  yüzü üstte ve aynı köşede yatar, böylece ikisi tek bağlamada çalışır; kontrol noktası matkabın
  ucudur (düzeltmeler takım tablosunda, `G43 H`; GRBL her değişimde durur). X+ yönüne bakan matkap
  delerken +X'e ilerler, yani −X'e bakan kenarı deler; birden çok yönü olan matkap, programın
  çevirmenizi istediği açı kafasıdır. Her program benzetilip denetlenir: matkap deliklerinin içi ve
  ekseni dışında panele değmez, her delik delik planında yazan yere derinliğine kadar delinir,
  matkabın uzanabildiğinden derin olmaz, tablaya inmez.
- **Homag için woodWOP MPR — deneysel** (Delikler sekmesi ▸ *woodWOP MPR (Homag)*; Makine profili ▸
  Makine üreticisi biçimleri): `MPR` klasöründe her panel tarafına bir woodWOP programı.
  `<parça kimliği>__<dolap>__<parça>__1.mpr` en çok işi olan yüzü üstte tutar (levhadakiyle aynı yüz):
  o yüzün dikey delikleri (`BohrVert`), bütün kenar delikleri (`BohrHoriz`, yatay delme ünitesi için),
  kanallar ve cepler (`Tasche`; kenara çıkan kanal kenarı 10 mm geçer) ve tezgâh kesimleri (içinden
  kontur frezeleme); `__2.mpr` parça X ya da Y etrafında çevrildikten sonraki öbür büyük yüz (Makine
  profili ▸ Levhalar ▸ Parçaları çevir), asla aynalanmaz. X boy boyunca, Y en boyunca, Z0 alt yüz;
  cepler ve kesimler girdiğiniz freze takım numarasını kullanır (varsayılan 101, HOMAG'ın kendi
  örneklerindeki numara). Her dosya yazılmadan önce bağımsız bir okuyucuyla geri okunur ve 3B delik
  planıyla karşılaştırılır (konum, çap, derinlik, yüz, delme yönü, ikinci tarafın çevrilişi); farklı
  olan yazılmaz. Kaynaklar: HOMAG'ın MPR4x biçim açıklaması ve woodWOP 9.0.152'nin yazdığı dosyalar.
  Biesse CIX ve SCM Xilog yazılmıyor: açık kaynaklardaki tarifler hangi yüzün hangisi olduğunu ve
  referans köşesini söylemiyor.
- **CAMotics ile bağımsız G-kodu denetimi** (`python tools/camotics_check.py --pictures`): yüz, levha,
  kenar, yatay delme ve ikinci yüz programlarını GRBL, LinuxCNC ve FANUC tarzı denetleyiciler için
  ücretsiz CAMotics benzetim programından geçirir (kendi yorumlayıcısı ve kesim benzetimi), hareketlerini
  Freeniture'ın benzetimiyle karşılaştırır ve benzetilen parçayı delik planıyla denetler (her delik, kanal
  ve kesimde derinlik, deliklerin yanında üst yüzün sağlamlığı, kaldırılan hacim, levhadaki her parçanın
  serbest kalması); CAMotics penceresinde açılacak `.camotics` projeleri ve sonucun resimlerini yazar.
- **İşçilik ve teklif** (Maliyet sekmesi): ebatlama, bantlama, delik, kanal, tezgâh kesim ve
  birleşimleri, montaj ve aksesuar montajından atölye süresi; işlem başına saat
  ücreti ve hazırlık süresi (fiyatlarınızla saklanır); genel gider, kâr ve KDV; müşteri, tarih,
  geçerlilik, firmanızın bilgileri (ad, adres, telefon, vergi numarası) ve ödeme/teslim koşullarınız (**Firma ve
  koşullar ▸**, teklifler arasında saklanır), müşterinin okuyacağı kalem açıklamaları (ölçü, gövde levhası,
  malzemesiyle kapak ve çekmeceler, kulp) ve toplamlarla **teklif PDF'i** (isterseniz iç maliyet dökümüyle). Her teklif
  bir numara alır (`T-2026-0001`; ön ek sizin, her yıl yeniden 1'den) ve **Teklif geçmişi…** içinde
  saklanır (kullanıcı veri klasörünüzde; bir teklifin üzerine asla yazılmaz): durumunu seçin (taslak,
  gönderildi, kabul, ret), PDF'ini yeniden yazın, yeni teklif olarak kopyalayın ya da müşteri ve
  notlarını kullanın. **Zaman çizelgesi CSV** işlem başına Freeniture tahminini ve ölçtüğünüz dakikalar
  için boş bir sütunu yazar; **Ölçülen süreler…** doldurulmuş çizelgeleri okuyup işlem başına bir
  çarpan önerir, önceki ve sonraki sapmayı gösterir; yalnız işaretlediğiniz çarpanlar kullanılır.
  *Dolap başına* seçilince çizelgede her dolap (tezgâhlar) ve işlem için türü (alt, üst,
  boy, çekmeceli, köşe, açık, cihaz dolabı…) ve malzemesiyle bir satır vardır; birkaç doldurulmuş
  çizelgeden Freeniture işlem çarpanının üstüne dolap türü ve malzeme başına da çarpan önerir (her biri en
  az 3 kayıttan), satır satır sapmayı şimdi ve işaretli çarpanlarla gösterir.
- **FreeCAD çizim sayfaları** (Üretim sekmesi): seçili dolap ya da tüm proje
  için doğal TechDraw sayfaları: standart ölçekte ön, üst ve yan görünüş, genel ölçüler, sağda
  izometrik görünüş ve doldurulmuş antet. TechDraw'da düzenleyip FreeCAD'in kendi PDF, SVG ya da DXF
  dışa aktarımıyla kaydedin.
- **Çizim PDF'lerinde 3B görünüş**: her dolap çizim sayfasının sağında parçalardan çizilmiş,
  gölgeli bir izometrik resim vardır ("Perspektif görünüm", ölçeksiz), kapaklar kapalı; kapaklı
  dolaplarda kapaksız küçük bir resim de (teknik çizim sekmesinde seçenek). Torna ve konik ayaklar
  olduğu gibi çizilir. Görünüşler ona yer bırakan en büyük ölçeği alır; notlar kutusuna sığacak kadar
  küçülür; hiçbir şey üst üste binmez.
- **Açık proje verisi** (Üretim sekmesi): tüm proje tek bir JSON dosyasında (parametreler, kimliği,
  ölçüleri, malzemesi, bantları, desen yönü, delik ve kanallarıyla her parça, tezgâhlar, aksesuarlar,
  maliyet); biçimi `mobilya/data/project.schema.json` JSON şemasında tanımlıdır. **Proje JSON içe
  aktar…** projeyi aynı parça kimlikleriyle yeni bir belgede yeniden kurar.

## Mutfak: oda ve cihazlar

Panelin üstünde **Oda ve cihazlar**'ı seçin; mutfak olmayan projelerde hiç görünmez. Altı numaralı
adım, sade sözcükler ve akla yatkın varsayılanlar (görüntüler İngilizce bölümde):

1. **Hazır mutfaklar**: tek adımda 3,6 m düz mutfak, 3,0 × 2,3 m L mutfak, 3,0 m paralel mutfak ya da
   4,2 × 3,8 m adalı mutfak (su, gider ve prizler işaretli) — oda, dolaplar, cihazlar; sonra istediğinizi
   değiştirin.
2. **Oda ve duvarlar**: biçimi seçin (tek duvar, L, U, paralel) ve yalnız duvar uzunluklarını yazın.
   Duvar 1, odada dururken solunuzdaki duvardır; ötekiler saat yönünde sıralanır. Kalınlık, yükseklik
   ve köşe açısı (varsayılan 90°) bir tık ötede.
3. **Pencere, kapı, kolon**: pencere, kapı (menteşe tarafı, içeri/dışarı açılış; açılma alanı çizilir),
   kolon, duvar nişi, tesisat kutusu ya da priz, su, gider, gaz noktası; her biri duvar başından ölçülen
   birkaç alanla. Kutular duvara sığmayan değeri kabul etmez.
4. **Cihazlar**: ne istediğinizi (buzdolabı, bulaşık makinesi, fırın, mikrodalga, ocak, eviye,
   davlumbaz, çamaşır makinesi, ocaklı fırın) ve bir model seçin; program gerekeni yapar ve doğru
   duvarda ilk boş yere koyar:
   - solo buzdolabı, çamaşır makinesi, bulaşık makinesi ya da bacalı davlumbaz için **dolap sırasında boşluk**;
     tam ankastre bulaşık makinesi ön panel (kesim listesinde, menteşesiz) ve önünde baza alır, tezgâh
     üstünden geçer;
   - ankastre fırın (alt ya da boy dolabı), fırın + mikrodalga, ankastre buzdolabı (178/122/88 cm niş,
     bir ya da iki kapak) ya da gömme davlumbaz için **cihaz dolabı**: niş cihaza göre ayarlanır,
     çevresindeki tablalar arkaya 50 mm kala biter ve hava için cihazın arkası açık kalır; altında
     çekmeceler, üstünde kapak ve raflar;
   - sığdığı bir alt dolabın tezgâhına **ocak ya da eviye** deliği (fırın varsa ocak onun üstüne gider).
5. **Ada ya da yarımada** (K+): bir duvardaki dolap sırasının karşısında **ada** ya da bir dolap sırasının
   ucundan (kör köşe dolabından sonra) odaya dönen **yarımada**. Uzunluğunu, sıraya geçiş koridorunu ve
   oturma tarafı olup olmadığını verin; kutular odaya sığana kadar gider (her yanda geçiş kalır), sığmayan
   hiçbir şey önerilmez. Dolaplarının arkasına dekor panel, görünen uçlarına dekor yan panel gelir; tezgâh
   bar tabureleri için arkadan 300 mm taşar.
6. **Kontrol ve duvara sığdırma**: ne yapılacağını söyleyen kısa cümleler, örneğin *"Duvarda 37 mm boşluk
   kalıyor: sağa 37 mm dolgu eklendi"*. Bir düğme dolap sıraları ile duvarlar arasındaki boşlukları dolguyla kapatır
   (ya da bir dolabı genişletir). Kontroller: pencere önünde, kapının açılma alanında ya da kapı önünde
   duran, kolona çarpan, duvardan uzun dolap sırası; pencere denizliğine fazla yakın tezgâh; pencere altında,
   boy dolabına, buzdolabına ya da duvara 300 mm'den yakın, davlumbazsız ya da davlumbazı 650 mm'den alçak
   ocak; eviyeden uzak bulaşık makinesi; duvara doğru açılan buzdolabı kapağı; köşede bulaşık makinesi ya
   da fırın kapağı; cihazına küçük gelen niş ya da boşluk; iç içe giren birimler. K+ ile: ada ve yarımada
   çevresindeki geçişler (çalışılan önde en az 1000 mm, uçlarda ve arkada 900 mm, oturanların arkasında
   800 mm; bir düğme adayı kaydırır); teknik föyünün istediğinden alçak davlumbaz (gazlı ocakta daha yüksek;
   bir düğme yukarı asar), tavana yetmeyen ya da sığmayan baca; odada tesisat noktaları işaretlenince her
   cihaz onlara göre: eviye, bulaşık ve çamaşır makinesine yakında su ve gider, gazlı ocağa gaz, fırın,
   ocak, buzdolabı, davlumbaz ve mikrodalgaya priz; eviyenin ya da ocağın hemen yanında priz olmaz.

Oda varken her yeni dolap bir duvara dayanır (**9. Konum**: otomatik ya da duvar ve başından uzaklık);
dolap sıraları L ve U köşelerde döner, köşe dolapları (alt dolaplar ve K+ ile L ve kör köşe üst dolapları)
köşeye gider ve sıra orada döner, bir duvar değişince ona dayalı dolaplar da onunla kayar. Dik açıyla
birleşmeyen duvarlarda tezgâhlar kendi yönünde levhalardır; iki sıranın birleştiği yerde **gönye**
kesilir (kesim listesi levhanın kesildiği dikdörtgeni tutar; 3B model, DXF ve G-kodu gönyeli şekli, cıvata
yuvaları gönyeye dik, notlar açıyı verir). Tezgâh boy dolabına dik kesilip silikonla biter, ucu görünen
yerde uç bandı alır; dolap sırasının görünen uçlarını **dekor yan paneller** (kapak malzemesi, yerden üste,
kapaklarla aynı hizada) kapatır, kesim listesinde yer alır ve içeriden vidalanır. Duvarlar gerçek açıklıkları olan yarı saydam FreeCAD katılarıdır; cihazlar 3B'de,
çizimlerde ve STEP'te gri yer tutuculardır ama kesim listesine, levha planına ve maliyete girmez.
**Oda** sekmesi planı ve odadan görünen her duvarı (ve her adayı) gösterir, **oda çizimi PDF**'ini (geçişleri
ölçülü plan, gerçek ölçekte duvar ve ada görünüşleri) kaydeder, odanın FreeCAD'e özgü **TechDraw
sayfasını** yapar (tek standart ölçekte plan ve görünüşler, tek Geri al adımı), **cihaz listesi**ni (CSV;
üretim raporunda da özetlenir) kaydeder ve
**cihaz kataloğu**nu tutar: her ölçüyü değiştirin ya da kendi modelinizi ekleyin; fiyatlarınızın
yanında saklanır, güncellemeler üzerine yazmaz.

Varsayılan cihaz ölçüleri (Avrupa; cihazın montaj kılavuzuyla doğrulayın): fırın nişi 560–568 ×
595–600 × 550 mm (600 yapılır); kompakt fırın 450–455; mikrodalga nişi 362–382 (38 cm, 380 yapılır) ve
450–455 (45 cm); tam ankastre bulaşık makinesi 60/45 cm, 815–875 mm yükseklik; ankastre buzdolabı nişi
1772–1788 (1780 yapılır), 1218–1224, 874–880 mm, 560–570 genişlik, 550 derinlik; solo buzdolabı 60/70 cm
(boşluk 620/720), gardırop tipi 91 cm (940); çamaşır makinesi 60 cm, 850 mm yükseklik; ocak 60/75/90 cm
(delik 560×490, 750×490, 860×490), gazlı ocak 60 cm (560×480); eviye delikleri 560×460, 760×460, 860×480;
bacalı davlumbaz 60/90 cm, ocaktan en az 650 mm yukarıda (gazlıda 750), Ø150 baca, bacasıyla 640–1100 mm
yükseklik; üst dolapta gömme davlumbaz 60 cm, üstündeki tablalarda Ø160 baca deliği. Davlumbaz alanları
(baca, ocağın üstündeki yükseklik, bacayla yükseklik) katalogda sütundur: davlumbazınızın teknik föyündeki
değerleri oraya yazın.

## Kataloglar ve birimler

**Kataloglar ve birimler…** (araç çubuğu, menü ve Aksesuar sekmesindeki düğme) üç sekmedir:

- **Aksesuar**: Türkiye'de kullanılan üreticilerin menteşe ve çekmece rayı sistemleri, ürün kodları ve her
  değerin alındığı katalogla (baskısıyla) — **Blum** (CLIP top BLUMOTION 110° INSERTA ve vidalı, 105° vidalı;
  TANDEM plus BLUMOTION 560H), **Hettich** (Sensys 8645i TB 45 ve TH 52; Actro 5D L, Quadro V6 YOU M),
  **Grass** (Tiomos 110°; Dynapro 40 kg) ve **Samet** (Master Soft-Close 45/48, Star 48; SO Class 46 mm
  bilyalı, SmartFull gizli ray). Sistemi dolabın *4. Kapak ve çekmeceler* adımında, yeni
  dolaplar için varsayılan olarak ya da **projenin tüm dolapları** için bir kerede seçin (tek Geri al adımı).
  Freeniture standardı (üreticisiz) varsayılan olarak kalır; siz seçmedikçe hiçbir şey değişmez. Bir sistemle:
  menteşe kapları, kap dübelleri ve montaj tabanı delikleri teknik föydeki gibi delinir — kap kenar mesafesi
  ve taban, üreticinin bindirme kuralından gelir (örn. Blum: bindirme = 11 + kap kenar mesafesi − taban
  mesafesi), kapak dolabın bindirmesini tam kapatır; gizli raylarda çekmece kutusu kataloğun istediği gibi
  olur (iç genişlik − 42 mm, ray boyu − 10 mm, taban ray için yukarıda) ve arka kanca delikleri açılır;
  aksesuar listesi ürün kodlarını gösterir, maliyet fiyatı ürün koduna göre alır. Dolap sistemin bir
  kopyasını dosyasında saklar: kütüphane güncellemesi kaydedilmiş bir tasarımı asla değiştirmez. Bir
  tedarikçinin ya da başka bir atölyenin **kütüphane dosyası** (JSON, `mobilya/data/hardware/*.json`
  biçimi) içe aktarılır — kataloğunuzda olan hiçbir şey sormadan değiştirilmez — kendi sistemleriniz de
  başkaları için dışa aktarılır.
- **Malzemeler**: ülkelere göre levha kütüphaneleri — **Türkiye** (Kastamonu Entegre, AGT, Yıldız Entegre,
  Starwood: gerçek levha ölçüleri 2800×2100, 3660×1830, 2800×1220, 2440×1830 ve kalınlıkları; MDF lam, yonga
  levha, parlak, mat lake, folyo, akrilik, kompakt laminat) ve **Avrupa ve uluslararası** (Egger 2800×2070,
  Pfleiderer, Finsa, 4 × 8 ft kontrplak). Malzeme listelerine eklenir; hazır adlar (Suntalam, Laminat
  Tezgah…) kalır. Fiyat hiçbir zaman verilmez: fiyatlar sizindir.
- **Birimler**: milimetre (varsayılan), inç kesirli (23 5/8″) ya da ondalık (23.625″). Paneldeki ölçü alanları,
  kesim listesi, etiketler, çizimler, oda çizimi, rapor ve teklif ölçüleri bu birimde gösterir; her zaman
  başka bir birim yazabilirsiniz: `600 mm`, `60 cm`, `23 5/8`. Levha ve bant kalınlıkları, aksesuarlar ve
  delikler (32 mm sistemi) mm kalır; model, JSON verisi, delik planı, DXF ve G-code dosyaları her zaman mm'dir
  (makinelerin birimi).

Her kütüphanenin değerleri kaynaklarıyla `mobilya/data/hardware/*.json` dosyalarında listelenir;
satın aldığınız aksesuarla karşılaştırın.

## Bağlı parçalar (deneysel)

> **Deneysel ve varsayılan olarak gizli.** Bağlı parçalar henüz bitmedi: menüler, sonuçlar ve dosyalar değişebilir;
> şimdilik üretim için değildir. Denemek için: ⚙ › **Gizli menüler** › *Deneysel özellikleri göster*.

**Bağlı parça**, ölçüsü ve yeri yazılan koordinatlardan değil çevresindeki yüzlerden gelen bir levhadır: dolabın
iki yanının iç yüzleri arasında bir raf, altı ile üstü arasına eşit dağıtılmış dört raf, odadaki bir nişte zeminden
tavana iki duvar arasında bir bölme, başka bir bağlı parçanın üstünde bir raf. **Mobilya türü**'nde **Bağlı
parça**'yı seçin, sonra yüzleri listelerden seçin (nesne ▸ parça ▸ taraf, örn. "Dolap 1 ▸ Sol Yan ▸ iç yüz"):

- **Yerleşim**: oturduğu yüz, boşluğu ve levhanın o düzlemde nerede durduğu (ötesinde, ortasında, berisinde); ya da
  bir başlangıç ve bir bitiş yüzü arasına **eşit dağıtılmış** kopyalar ya da bir yüzden adım adım, iki yüzün
  ortasında adım adım veya verilen uzaklıklarda **tekrarlanan** kopyalar.
- **A yönü** ve **B yönü**: bir ilk yüz (boşluğuyla), sonra ikinci bir yüz — ölçü yüzleri izler — ya da ilk yüzün
  dışına veya içine doğru sabit bir ölçü.
- **Levha modeli** (malzeme, kalınlık, bantlı kenarlar L1 L2 W1 W2 ve bant kalınlığı, desen, iyi yüz): kataloğun
  levhaları (ve seçilen malzeme kütüphaneleri) ya da atölyenin kendi modelleri; parça bir kopyasını saklar.

Levha siz yazarken metin olarak görünür; levha olamayacak her şey nedeniyle reddedilir: yüzler arasında yer
kalmaması, levhayı bir yanda açık bırakan yüzler, üst üste binen ya da sığmayan kopyalar, birbirine daire gibi
bağlanmış bağlı parçalar. Bir yüz kayınca — dolap
panelde ya da FreeCAD'in özellik düzenleyicisinde genişletilince, duvar oynayınca, alttaki bağlı parça değişince —
levha aynı Geri al adımında onu izler (yüz FreeCAD'de bir özellikse FreeCAD ifadeleriyle kendiliğinden). Parçası
kalkan yüz (parçaya özel ayarla kaldırılmış bir raf) **yüzü yok** durumuna geçer: levha son ölçüsünü korur, nedeni
gösterilir, parça geri gelince yeniden bağlanır. Bağlı parçaların üretim kimlikleri vardır (`M1-B2-01`); kesim
listesinde, bantlama listesinde, levha planında, maliyet ve teklifte, etiketlerde, raporda, JSON verisinde, STEP'te
ve CNC dosyalarında yer alırlar. Komutlar: `bound_create`, `bound_update`, `bound_delete`, `bound_describe`,
`bound_faces`, `bound_nearest`, `bound_space`, `panel_model_*` ([docs/API.md](API.md)).

**Birleştirmeler** (bağlı parça sayfasının 4. adımı): levhanın her yüzü bağlı olduğu yüze, Freeniture dolaplarını nasıl
birleştiriyorsa öyle bağlanır; delikler **iki** levhaya da açılır:

- bir **kural takımı** levhanın ne olduğuna göre ne alacağını söyler: Freeniture ile gelen *Atölye standardı* rafı
  komşusunun 32 mm sıralarındaki **raf pimlerine** oturtur (önünden ve arkasından 37 mm içeride; dolap yanında
  dolabın kendi sıraları, altında ve üstünde ikişer ayar deliği), bölmeyi **eksantrikle** bağlar (Minifix 15 ve her
  birinin 32 mm yanında bir kavela; ilki bağlantının ucundan 50 mm, aralık en çok 600 mm) ve arkalığı **kanala**
  geçirir (arkalık çevresindeki levhaların içine girer: eksi bir boşluk; kanal 0,5 mm geniş ve 1 mm derin). Başkaları
  da gelir (her yerde eksantrik, kavela ve tutkal, konfirmat vida, bağlantısız); atölye kendi takımlarını kaydeder
  (`joint_set_save`, içe ve dışa aktarılan bir kural dosyası; hiçbir şeyin üzerine sormadan yazılmaz) ve parça bir
  kopyasını saklar;
- **Tüm yüzler** her yüze uyduğu yerde tek bir kural verir; her yüzün (atölyenin dediği gibi adlandırılmış: *sol uç*,
  *arka kenar*, *alt yüz*) kendi kuralı da olabilir: eksantrik, kavela, konfirmat, raf pimi, kanal, yalnız tutkal,
  bağlantı yok;
- **duvara, zemine ve tavana delik açılmaz**: onlara değen yüze aksesuar satırı olarak **duvar çıtası** (raf: 400 mm'de
  bir dübelli çıta) ya da **köşebent** (bölme) gelir;
- sayfa her yüzün neye değdiğini ve ne aldığını (✓ yapıldı, · hiçbir şeye değmiyor, ○ kullanılmadı ve nedeni) ve
  levhanın birleştirmeleriyle küçük bir çizimini gösterir; **Değişiklikleri uygula** tek Geri al adımıdır.

Delikler **hiçbir zaman başka bir delikle buluşmaz**: her birleştirme iki levhadaki deliklerle dolapların kendi
kurallarıyla (ve levhanın içinde her yüzden) denetlenir; buluşacak bir eksantrik ya da kavela sırası bağlantı boyunca
kayar (önce 16 mm, bölmenin sağ yüzündeki traversler gibi); yine delinemeyen bir birleştirme — ya da yüzün alamayacağı
bir kural (çok ince, kapak, duvar, değdiği bir şey yok, vida başları başka bir dolaba dayanıyor) — Geri al adımı
eklenmeden nedeniyle reddedilir. Delikler iki levhanın 3B modeline (bağlı levhanın uç delikleri dolap FreeCAD'in
özellik düzenleyicisinde genişletilince bile onu izler), delik planı PDF'ine, delik listesine, DXF, G-code, kenar,
yatay, levha ve woodWOP programlarına (her biri yazılmadan önce denetlenir), aksesuar listesine ve maliyete,
etiketlerdeki delik sayısına, işçiliğe ve JSON verisine gider. Bir dolabın kendi delikleri yalnız bağlı parçanın
değdiği yerde değişir. Komutlar: `bound_joints_set`, `bound_joints_reset`, `bound_joints`, `joint_set_*`.

**Kenar bantları ve yüzler**: görünen uzun kenar (L1, levha modelinin varsayılan bandı) parçanın bağlı olduğu bir
yüze (duvar, yan) dayanmayan kenardır, sonra öndeki; **iyi yüz** parça seçmedikçe levhanın durduğu yerden bulunur —
dayandığı şeyden uzaktaki yüz, yatan levhanın üstü (1,5 m'nin üstünde altı), dikey levhanın ön yüzü (yoksa sol yüzü)
— ve eksantrik yuvaları, levha hangi yüzden yerleştirilmiş olursa olsun öbür yüze açılır. Levha modelinde olmayan bir
kalınlık, malzemenin o kalınlıktaki modelini alır; malzeme o kalınlıkta gelmiyorsa reddedilir (kalınlığı farklı eski
bir parça bildirilir). 10 mm'den dar (bitmiş ya da kesilecek ölçüde) levha reddedilir; bir raf başka bir levhanın hemen
üstünde pime oturtulmaz; 7×50 konfirmat en çok 25 mm'lik levhadan geçer; kısa eksantrik birleştirmelerinde iki
eksantrik ortada tek kavelayı paylaşır; bir dolabın ray kılavuz deliğini götürecek bir birleştirme önce kayar
(bağlantılar ortaya doğru, uçlardan en az 22,5 mm); köşede buluşan iki duvar çıtası üst üste binmez (kısası 20 mm kısa
kalır); dolap derinliğine dik duran levha yalnız arkada (ya da kanalda) arkalıktır, yoksa bölmedir. Yerleşim yüzü
kalkan bağlı parça dolabıyla birlikte taşınır; boşluğa bakmayan yüzler arasına dağıtılan kopyalar bildirilir.

**Açılı yüzler**: eğik tavan altındaki çatı katı dolabı, açılı duvarlı bir niş, bir köşe dolgusu.
Levhayı bitiren bir yüz açılı durabilir — bir **eğik tavan**, açılı bir duvar, ana nesneye göre dönük bir levha — ve
levha **yamuk**, **üçgen** ya da başka bir dışbükey biçim olur; yine yerleşim yüzüne dik, düz bir levhadır (eğime
dayanan rafın arka kenarı **açılı kesilir**). Önce açılı yüzleri seçin: bir yönün iki yüzü paralel olmayabilir (bir
kama), öbür yön onu iki yüzle, sabit bir ölçüyle (kesildiği dikdörtgenin ölçüsü) ya da *öbür yüzlerin buluştuğu
noktaya kadar* (üçgen) kapatır.

- **Eğik tavanlar** oda adımında (**Eğik tavan (çatı katı)**: başladığı duvar, diz duvarı yüksekliği, açı; ya da
  komutlarla iki yükseklik): tavan düz tavana ulaşana dek odaya doğru yükselir, saydam duvarlar ona göre kesilir ve
  bağlanılacak bir yüzdür ("Oda ▸ Eğik tavan 1"). Duvardaki hiçbir şey onun üstüne çıkamaz. Açıyı değiştirin, altındaki
  her levha odanın tek Geri al adımında onu izler.
- **Köşeler**: açılı bir yüze gelen uç **yüz boyunca kesilir** (tam temas), **en yakın noktada gönyesinde** kesilir
  (testerede daha kolay: levha yüzden uzak kalır) ya da iki levhanın buluştuğu yerde **açıortaya** kesilir (gönye
  birleşim: iki levha da aynı adımda kesilir — 90°'de de).
- **Çıktılar**: 3B levha kutusundan kesim artıkları çıkarılmış hâlidir (tek geçerli katı, gerçek hacmi; STEP de öyle);
  kesim listesi dikdörtgeni "kesim: yamuk" notuyla tutar, levha planı biçimi dikdörtgenin içinde gösterir; DXF, G-code
  ve SVG gerçek biçimi testere ölçüsünde keser (her program gibi denetlenir; levha programları dikdörtgeni keser ve
  bunu söyler); etiketler biçimi çizer; kenar bantları gerçek kenarlar boyunca ölçülür (açılı kenar daha uzundur);
  notlar her açılı kenarın uzunluğunu ve açısını, her açılı kesimi verir; JSON biçimi ve dış hatları taşır.
- Açılı bir kenardaki **birleştirmeler** gerçek uzunluğunu izler (eğim boyunca duvar çıtası); o açıda çalışmayan bir
  kural (raf pimi, eğime eksantrik) nedeniyle kullanılmaz; yamuğun gönyeli kenarı gerçek uzunluğunca birleştirilir ve
  hiçbir delik açılı bir kenardan dışarı çıkamaz.
- Sayfa levhayı "yamuk 1600/1000 × 600 × 18 mm" olarak, biçiminin küçük bir çizimiyle ve açılı her ucun köşe
  seçimiyle gösterir.

## Kendi şablonlarınız

Bir dolabı bir kez tasarlayın — bağlı raflarıyla, bölmeleriyle ve birleştirmeleriyle bir Freeniture dolabı, ya da bir
**yüz kutusunun** içinde duran yalnız bağlı parçalar — ve **kendi şablonunuz** olarak saklayın; sonra başka ölçülerde
yeniden yapın, bağlı parçalar yüzlerine göre izler.

- **Şablon olarak kaydet…** (bağlı parça sayfasında **Şablon ▾**, araç çubuğu, Freeniture menüsü ya da şablon
  listesinin sonu): neyin
  saklanacağını seçin — seçili dolap ve bağlı parçaları, seçili bağlı parça ve üzerinde durdukları ya da bütün proje
  —, bir ad, bir kategori ve bir açıklama, yeniden yapılırken sorulacak değerler: genişlik, yükseklik ve derinlik her
  zaman (izin verdiğiniz en küçük ve en büyük değerle), her bağlı parçanın adedi, adımı ya da boşluğu (örn. kendi
  verdiğiniz adla *raf sayısı*). Kaydetmeden önce Freeniture şablonu kendi ölçüleriyle yeniden yapar ve her levhayı
  (yeri, ölçüsü, kenar bantları, deseni) ve her birleştirmeyi (kuralı, sonucu, delikleri) tasarımınızla karşılaştırır:
  yalnız aynısı çıkan şablon kaydedilir. Dışarıdaki bir şeyin yüzü (odanın bir duvarı, zemin, başka bir dolap)
  nedeniyle reddedilir, ya da — işaretlerseniz — bir yüz kutusunun yüzüne dönüştürülür: zeminle tavan ve iki duvar
  arasındaki bir nişte duran bölme kendi ölçüsünde bir şablon olur. Dolap parçalarını, parçaya özel ayarlarını ve
  aksesuarını; bağlı parçalar levha modellerinin ve kural takımlarının kopyalarını saklar.
- **Yeniden yapmak**: şablonlarınız **Şablon** listesinde **— Kendi şablonlarım —** altındadır, her biri levhalarından
  çizilmiş bir resimle. Birini seçince değerleri (her biri aralığıyla) ve nereye gideceği sorulur — bir dolap gibi:
  dolap sırasının sonraki boş yeri, odanın bir duvarı ya da bir konum — ve sonuç siz yazarken gösterilir (uymayan bir
  değer hiçbir şey yapılmadan nedeniyle reddedilir). **＋ Oluştur** dolapları, yüz kutusunu ve bağlı parçaları
  birleştirmeleriyle **tek Geri Al adımında** yapar.
- **Kendi şablonlarım…**: her şablon resmiyle; kullanın, yeniden adlandırın, kopyalayın, silin, başka bir atölyeyle
  paylaşmak için **dışa aktarın**. **İçe aktarma** dosyadaki her şablonun yapılabildiğini denetler ve sizinkilerden
  hiçbirinin yerine sormadan yazmaz (farklı olan bir şablon sizinkinin yanına kopya olarak eklenebilir). Kitaplık
  kullanıcı veri klasörünüzde bir dosyadır (`own_templates.json`, biçimi `mobilya-own-templates`; önceki dosya `.bak`
  olarak saklanır).
- **＋ Yüz kutusu** (bağlı parça sayfasında **Şablon ▾**): verdiğiniz ölçüde bir kutunun içine bakan altı yüz; dolap olmadan içinde
  tasarım yapmak için. Yanları, üstü, altı ve rafları yüzlerine bağlayın. Kendisi levha değildir (kesilmez,
  listelenmez, delinmez); FreeCAD'in özellik düzenleyicisinde büyütülünce bağlı parçaları izler.

**Kendi şablonun** dersi (Dersler…, deneysel özellikler gösterilince) bunu beş adımda gösterir. Komutlar: `own_template_save`, `own_template_create`,
`own_template_list`, `own_template_describe`, `own_template_rename`, `own_template_duplicate`, `own_template_delete`,
`own_template_import`, `own_template_export`, `face_box_create`, `face_box_update`, `face_box_delete`
([docs/API.md](API.md)).

**Tıklayarak**: **Bağlı parça** seçiliyken 3B görünümde levhanın gireceği boşluğa tıklayın — açık bir
dolabın arkalığına, orada gördüğünüz bir yana ya da rafa, bir duvar nişinin dibine ya da bir kapağın üstüne.
Freeniture tıkladığınız dolabın ya da duvarın her yönünde o boşluğu neyin kapattığını bulur (boşluğa bakan en yakın yüz;
açık önde yanların ön kenarlarının düzlemi; kapakların ve çekmece klapalarının arkasına bakılır), yüzleri adları ve
uzaklıklarıyla listeler, 3B görünümde yapılacak levhayla birlikte saydam olarak gösterir — henüz hiçbir şey yapılmaz.
**Raf** (yatan), **Dikme** (öne dik) ya da **Ara levha** (öne paralel; **⇅** sırayla çevirir), **Eşit dağıt**
(eşit aralıklı kopyalar; tek levha ortaya oturur) ya da **Yüze koy** (tıklanan yüzün ötesinde, ortasında ya da
berisinde, bir boşlukla), adet ve kalınlık seçin, sonra büyük **＋ Buraya raf** / **＋ Buraya dikme** / **＋ Buraya ara
levha** düğmesine basın: tek Geri al adımı. Formdaki bir yüzün yanındaki **⌖**, 3B'de tıklayacağınız bir sonraki yüzü
alır (**Esc** vazgeçer). Bir bağlı levhaya tıklamak onu açar, bütün kopyalarını seçer ve bağlı olduğu yüzleri
gösterir; düğmeleri onu hemen değiştirir, her biri tek Geri al adımı. Sade sayfa tıklama akışını ve büyük düğmeleri
gösterir, yüz listeleri bir tık uzaktadır (**Alt+1…5**; **Tüm ayarları göster** açar). **Bağlı parça: nişe raf**
dersi adım adım gösterir.

## Freeniture'ı öğrenmek: dersler, resimli ipuçları, klavye, diller

- **Dersler** (sarı yardım kutusunun altında **🎓 Dersler**, araç çubuğunda ve menüde **Dersler…**): FreeCAD'in
  içinde 5–7 adımlık kısa dersler — ilk dolabınız; kapaklar, çekmeceler ve tıklanarak değiştirilen tek bir
  parça; eviyeli, bulaşık makineli, ocaklı ve davlumbazlı bir mutfak; delik planı, etiketler, levha planı ve CNC
  programları; üretici menteşeleri ve inç; deneysel özellikler gösterilince ayrıca bir nişe tıklanarak konan ve
  dolabı izleyen bağlı bir raf ve kendi şablonunuz. Panelin üstündeki
  yeşil kutu ne yapılacağını küçük bir çizimle söyler, turuncu çerçeve düğmeyi gösterir; **İleri** yalnızca adım
  gerçekten yapılınca yanar: ders kendi projesini komut katmanının okuma komutlarıyla okur (500 mm genişliğinde bir
  dolap, bir delik yukarı alınmış bir raf, ocağın üstünde bir davlumbaz…). Her ders kendi projesinde çalışır; sizin
  projelerinize hiç dokunmaz. **Dersten çık** dersin projesini kaydeder (FreeCAD kullanıcı veri klasöründe
  `Freeniture/lessons/`) ve sizin projenizi geri getirir; **Kaldığım yerden devam et** sürdürür — FreeCAD kapatılıp
  açılsa bile.
- **Resimli ipuçları**: kapak boşluğu, kapak bindirmesi, baza ve geri çekmesi, kanallı arkalık, raf pimi delikleri,
  minifix ve konfirmat (kılavuz delik), menteşe, raylar, kulp delikleri, çerçeveli kapak, tezgâh taşması ve tezgâh
  deliği ile *Bu parça*'da kenar bandı ve desen yönünde ipucu, programın çizdiği küçük bir resimdir (açık ve koyu
  temada), sade bir cümle ve — sade arayüz kapalıyken — Freeniture'ın kendi kurallarından gelen ustalık ölçüleri.
  Klavyeden **Ctrl+F1**.
- **Klavye ve okuma**: **Ctrl+Enter** Ekle ya da Uygula'ya basar, **Alt+1…9** formun bir adımını açar, **Tab** bir
  adımı yukarıdan aşağı gezer; yalnızca işaret gösteren düğmelerin (−, +, ▲, 110°) ekran okuyucu için adı vardır;
  **Yazı boyu…** (%100, %115, %130) — panel yine 1366 × 768 ekrana sığar.
- **Başka diller**: `mobilya/translations/<kod>.json` kataloğu olan her dil **Dil…** listesinde görünür (ne kadarı
  çevrildiğiyle); `python tools/i18n_kit.py coverage | template <kod> | merge <kod> <dosya>` çevirmene yardım eder —
  bkz. [CONTRIBUTING.md](../CONTRIBUTING.md). Makine çevirisi konmaz.

## Ölçüler, dosyalar ve kurallar

Ölçüler mm'dir (ya da inç, bkz. *Kataloglar ve birimler*): X genişlik, Y derinlik, Z yükseklik. Gövde derinliği arkalık dahildir; kapak ve
klapalar öne eklenir. CNC dosyaları yeni bir klasöre, panel yüzü başına bir DXF olarak yazılır
(yüze dışarıdan bakılır, sol alt köşe 0,0). Katmanlar: `OUTLINE`, `DRILL_D<çap>_Z<derinlik>`,
`DRILL_D<çap>_THROUGH`, `COUNTERSINK_…`, `POCKET_15DEG` (şablonla açılır, CNC'de delinmez),
`GROOVE_W<genişlik>_Z<derinlik>` (kanal, kapalı dikdörtgen olarak). Katman
adları makinelerin tanıması için İngilizcedir. Ölçüler yaygın 32 mm sistemine ve Avrupa bağlantı
elemanlarına göredir; tedarikçinizin kataloğuyla doğrulayın.

**Maliyet** sekmesine girdiğiniz fiyatlar yalnız bu bilgisayarda, FreeCAD kullanıcı veri klasöründe
(`Freeniture/materials.local.json`) saklanır; güncellemeler üzerine yazmaz, her kayıt önceki dosyayı
`materials.local.json.bak` olarak saklar; elle düzenlendikten sonra okunamayan bir dosyanın üzerine hiç yazılmaz:
Freeniture bunu söyler ve siz düzeltene kadar dosyaya dokunmaz. Dışa aktarmalar var olan bir dosyayı yalnız sorduktan
sonra değiştirir; eskisi `.bak` olarak saklanır.

## Komutlar, betikler ve toplu işler

Panelin yaptığı her şey denetlenen JSON bağımsız değişkenleriyle bir **komut** olarak da kullanılabilir
([docs/API.md](API.md)): FreeCAD Python konsolunda bir betik için, pencere açmadan çok sayıda
dolap kurup kesim listesini yazan bir toplu iş dosyası için ve isteğe bağlı ajan bağlantısı için
(varsayılan kapalı; bkz. [başlangıç kılavuzu](KILAVUZ.md)). Yapılamayacak bir şey panelle aynı mesajla reddedilir; komut önce **önizlenebilir**
(`dry_run`: parçalar, kimlikler, uyarılar; hiçbir şey değişmez) ve tek bir Geri al adımıdır. Dışa
aktarmalar istenmedikçe dosyanın üzerine yazmaz; istenirse eskisini `.bak` olarak saklar.

```text
freecadcmd tools/mobilya_headless.py --pass siparis42.json   # toplu iş, pencere açmadan
freecadcmd tools/mobilya_headless.py --pass siparis42.json -- --dry-run   # yalnız denetim, atılacak bir kopyada
python -m mobilya.api --catalogue commands.json              # her komut ve şeması
```
