# Tablerond kullanım kılavuzu

## İlk tartışmanız

1. **Proje ekle** düğmesine basın ve katılımcıların okuyabileceği bir klasör seçin. İlk denemede boş bir klasör kullanın.
2. **Yeni sohbet** (Ctrl+N) düğmesine basın ve bir soru yazın. Şunu deneyin: “Notlarımı düzenlemek için iki yol öner. Her birinin bir avantajını söyle.”
3. Katılımcıları seçin. **Herkese sor** tek bir modelle de çalışır. Tartışma için en az iki koltuk seçin.
4. Alıcıları gözden geçirin ve **Başlat** düğmesine basın. İstediğiniz zaman duraklatabilir, bağlam ekleyebilir veya durdurabilirsiniz.

Model kotanızı harcamadan sahte yanıtları denemek için `python run.py --demo --open` komutuyla başlayın. Dosya işlemleri ve eklenen web sayfalarının açılması, demoda bile gerçektir.

Tablerond her sohbeti projenin içindeki `.tablerond/` klasöründe saklar. Bu klasörü `.gitignore` dosyanıza ekleyin.

## Pencere

Sol panelde üç sekme var: **Sohbetler**, **Kitaplık** ve **Ekipler**. **Ayarlar** bunların altında ve sağ üsttedir. Panel darken sekmelerde yalnızca simgeler görünür; adını görmek için üzerine gelin. Ortada açık belgeler sekmeler halinde durur: sohbetler, kitaplık konuşmaları, ekipler ve bu kılavuz. Sağdaki **Ayrıntılar** paneli, açık sohbet için iki sekme sunar: **Katılımcılar** ve modu, bütçeyi ve araçları içeren **Sohbet**. Panelleri yeniden boyutlandırmak için aralarındaki kenarları sürükleyin; bir paneli **Görünüm** menüsünden gizleyip gösterebilirsiniz.

- Üstteki arama alanı (Ctrl+K) projelerinizdeki sohbetlerde arar; **Kitaplık** sekmesi açıkken bağlı tüm kaynaklarda arar.
- **Görünüm → Bölünmüş görünüm** (Ctrl+\\) iki belgeyi yan yana gösterir. Bir sekmeye sağ tıklayıp **Diğer tarafa taşı**, **Yeni pencerede aç** veya **Diğer sekmeleri kapat** seçeneklerini kullanabilirsiniz. Ctrl+W geçerli sekmeyi kapatır.
- **Görünüm** menüsünde ayrıca **Yakınlaştır**, **Uzaklaştır**, **Gerçek boyut** (Ctrl+0), **Tema** ve **Düzeni sıfırla** vardır.
- **Yardım** menüsü bu **Kılavuz**u (F1) ve veri klasörünü gösteren **Tablerond hakkında** bölümünü açar.

**Ayarlar** (sağ üstteki dişli) en çok kullanılan ayarları başa koyar ve her değişikliği hemen kaydeder. **Genel** bölümünde **Dil** (yeniden başlatınca değişir), **Tema** ve **Bildirimler** ayarlanır. Bildirimler varsayılan olarak kapalıdır. **Mesaj metni olmadan** seçeneği yalnızca bir sohbetin durduğunu ya da sizi beklediğini bildirir; **Mesaj metniyle** seçeneği yanıtı da gösterir.

Pencereyi kapattığınızda iş hâlâ sürüyorsa Tablerond, sistem tepsisinde **Arka planda çalışmaya devam et** mi yoksa **Durdur ve çık** mı istediğinizi sorar. Yeniden açmak için tepsideki simgeyi kullanın.

Aynı uygulama tarayıcınızda bir sayfa olarak da çalışır. **Dosya → Tarayıcı sürümünü aç** seçeneğini kullanın ya da Tablerond'u `--browser` ile başlatın. Sayfada sol panel bir kenar çubuğudur, **Ayrıntılar** paneli ise panel düğmesiyle açılır. İndirilen sürüm, pencere açılamazsa sayfayı kendiliğinden açar.

## Bir model bağlayın

CLI, bilgisayarınıza kurulu bir programdır. API ise Tablerond'un bir modelle doğrudan bağlantı kurmasını sağlar. İkisi aynı sohbette birlikte yer alabilir.

- Tablerond, Claude Code'u, Codex CLI'ı ve bilinen diğer CLI'ları arar. Görmek için **Ayarlar → Katılımcılar** bölümünü açın. Bir CLI gerektiriyorsa **Oturum aç** düğmesine basın; sayfadaki kodu Tablerond'un gösterdiği alana yazın. **Dene** düğmesi CLI'ın yanıt verdiğini kontrol eder.
- Bir CLI bulunamadıysa **Yeniden tara** düğmesine basın ya da **CLI yolu** yanındaki **Göz at…** ile programı seçin. **Otomatik bul** bu seçimi geri alır. Yol, o CLI'ı kullanan her koltuğa, şablona ve sohbete uygulanır.
- **Model** altında bir model seçin ya da kimliğini yazın. Bazı CLI'lar ayrıca **Akıl yürütme düzeyi** sunar. Ek koltuklar farklı modeller kullanabilir.
- **CLI ekle**, istemi standart girdiden okuyan başka bir komut satırı programını bağlar. **Gemini ön ayarı** Gemini CLI'ı sizin yerinize doldurur.
- Bir API için **API ekle** düğmesine basın. Anahtarınızı veren hizmeti ve bölgeyi seçin. Model kimliğini tam olarak yazın ve hedefi kontrol edin. Anahtarı yalnızca **API anahtarı** alanına yapıştırın. **Ayarlar → API sağlayıcıları** profillerinizi listeler.
- Ollama veya LM Studio için güvenilir bir yerel sunucu başlatın ve **API ekle** altından seçin. Sunucunun verileri buluta aktarmadığından emin olun.

**Anahtarı bu bilgisayarda hatırla** seçeneği işletim sisteminizin korumasını kullanır. Yalnızca güvendiğiniz bir kullanıcı hesabında kullanın. Aksi hâlde anahtar, Tablerond kapanana kadar durur. **Anahtarı sil** kayıtlı anahtarı da kaldırır.

Bir profili kaydetmek hiçbir istek göndermez. **Dene** düğmesi para harcatabilir. Bir sohbet uygulamasına abonelik, API erişimini kapsamayabilir.

**Ayarlar → CLI güncellemeleri**, kurulu CLI'ları herkese açık sürümleriyle karşılaştırır. **Tümünü kontrol et** yalnızca herkese açık sürüm bilgisini okur. Kontrolü **Başlangıçta ve her 24 saatte bir** olacak şekilde açabilirsiniz. Tablerond güncellemeleri asla kurmaz; bu size kalır.

## Neyi paylaşacağınızı seçin

Bir API katılımcısı için **Proje erişimi** seçeneğini seçin. Klasörü ve modeli kontrol edin. Seçimleriniz bu projedeki bu profile uygulanır.

- **Her istekte** seçeneği, her gönderimden önce istemin tam metnini okumanızı sağlar. Reddederseniz hiçbir şey gönderilmez.
- **Sohbet başına bir kez** varsayılandır. Durdurduktan, dallandırdıktan veya yeniden başlattıktan sonra tekrar onaylayın.
- **Serbest tartışma**, seçilen profilin her seferinde sormadan yanıt vermesine izin verir. Harcama sınırlarına yine uyar.

Varsayılan olarak yalnızca sohbet metni paylaşılır. Dosyaları ve web sayfalarını ya da Git değişikliklerini **Şunları da paylaş** altında ayrı ayrı açın. Yanıtlar ve alıntılar, dosyanın kendisi hariç tutulmuş olsa bile o dosyadan bilgi içerebilir. Erişimi değiştirmek, daha önce gönderilmiş verileri geri almaz.

Bir istek sizi beklerken sohbette **İnceleme bekleniyor** görünür. Metni okumak için **İsteği incele** düğmesini açın, ardından **Bir kez gönder** ya da **Reddet** seçeneğini seçin.

## Bir tartışma yürütün

**Yeni sohbet**, **Proje**, **Konu** ve katılımcıları sorar. Bir **Şablon**, kod incelemesi gibi sık görülen bir görevi hazır doldurur. **Roller ve koltuklar** bir katılımcıya rol verir, aynı modelden ikinci bir koltuk ekler ya da bir koltuğu kaldırır. **Diğer seçenekler · dil, hız ve bütçe** şunları içerir:

- **Mod**: **Tartışma** katılımcıların birbirine yanıt vermesini sağlar; **Kör tur** önce ayrı ayrı görüşleri toplar, sonra tartışmayı başlatır; **Herkese sor** yanıtları birbirinden bağımsız tutar.
- Arayüz dilinden farklı olabilen **Tartışma dili**.
- Bunu destekleyen CLI'lar için **Web araması** ve en fazla 150 kelimelik **Kısa yanıtlar**.
- Üst üste belirli sayıda yanıttan sonra durmak için **Otomatik duraklatma eşiği** ve tüm sohbet için bir **Bütçe**.

Sohbet sürerken alttaki kutuya yazın ve göndermek için Ctrl+Enter'a basın. Tek bir katılımcıya sormak için `@Codex` (veya başka bir ad) yazın. **Duraklat**, süren yanıtların bitmesine izin verir; **Devam et** sürdürür; **Durdur** tartışmayı keser ve geçmişini korur. Bir katılımcının kartındaki **Şimdi yanıtla**, o katılımcıdan bir sonraki yanıtı vermesini ister.

Her mesajın kendi işlemleri vardır: **Alıntıla**, **Sabitle**, **Yeniden yanıtla**, **Buradan dallandır** ve **Kopyala**. En üstteki **Sabitlenenler** ve **Kararlar** önemli kısımları toplar. **Özet**, bir katılımcıdan kararları ve sonraki adımları derlemesini ister. **Hüküm**, bir **Hakem**den tartışmalı her noktaya karar vermesini ister. Konuşmayı kimin alacağını kontrol edin.

**Ayrıntılar** panelinde katılımcılarda yaptığınız değişiklikler bir sonraki yanıttan itibaren geçerli olur. Oradaki **Sohbet** sekmesi, çalışan bir sohbetin modunu ve hızını da değiştirir, **Materyal klasörü**nü gösterir ve **Yeniden adlandır** ile **Sohbeti sil** düğmelerini içerir. Silinen bir sohbet projedeki `.trash` klasörüne taşınır ve oradan geri yüklenebilir.

## Materyalleri paylaşın

Mesaj kutusunun yanındaki ataşı kullanarak **Dosya ekle**, **Proje dosyası ekle** veya **Web sayfası ekle** seçeneklerinden birini seçin. Sohbet oluştururken **Git değişikliklerini tartış…** seçeneği, işlenmemiş değişiklikleri ya da bir işleme veya daldan başka bir dala olan farkı ekler. Göndermeden önce seçiminizi gözden geçirin. Parolaları ve özel anahtarları mesajların ve eklerin dışında tutun.

Doğrudan API katılımcılarının proje klasörüne veya görsellere erişimi yoktur. İzin verilen metni, tartışmanın ve materyallerin son 60.000 karakterine kadar olan kısmıyla birlikte alırlar. Bir CLI proje dosyalarını okuyabilir. Yalnızca güvendiğiniz komutları kullanın.

Göndermediğiniz metin, her sohbet için taslak olarak saklanır.

## Maliyeti denetleyin

Düşük bir günlük çağrı sınırıyla başlayın. Bir profil hakkını koltuklar ve sohbetler arasında paylaşır. Deneme çağrıları, özetler ve hükümler de sayılır.

**Ad, limitler ve fiyatlar** bölümünü açıp **Günlük çağrı sayısı**, **En fazla çıktı tokeni** ve milyon token başına iki fiyatı ayarlayın. Token, metnin küçük bir parçasıdır. **Günlük limit (USD)** için bu fiyatlar gerekir. **Diğer seçenekler · dil, hız ve bütçe** altındaki **Bütçe**, tüm sohbeti sınırlar. **Ayrıntılar** paneli bugünkü çağrıları, bugünün tahminini ve son isteğin boyutunu, bazı CLI'lar için de kalan plan limitlerini gösterir.

Dolar tutarları tahmindir. Göndermeden önce Tablerond, tam yanıt için yer ayırır. Kullanım bilinmiyorsa tahmin olduğu gibi kalır. Bir isteği durdurmak ücretlendirmeyi engellemeyebilir. Sağlayıcıda da bir limit belirleyin.

## Planlar, görevler ve dışa aktarma

Bir **Özet**ten sonra **Sohbet** sekmesindeki **Görevler**, üzerinde anlaşılan adımları listeler. **PLAN.md dosyasını kaydet** bunları projeye yazar; var olan bir dosyanın üzerine yazmadan önce Tablerond sorar. **GitHub kayıtları aç** GitHub CLI'ı (`gh`) kullanır ve bir şey oluşturmadan önce sorar.

**Sohbet** sekmesindeki **Dışa aktar**, sohbeti **Konuşma dökümü (.md)**, **Sayfa (.html)** veya **Veriler (.json)** olarak kaydeder; en son özeti ya da hükmü ayrıca kaydeder. Paylaşmadan önce dışa aktarılan metni kontrol edin.

## Önerilen değişiklikleri inceleyin

Çalışma modu varsayılan olarak kapalıdır. **Ayarlar → Çalışma modu** bölümünden açın. Bundan sonra Claude Code ve Codex CLI ayrı bir Git dalını doğrudan düzenleyebilir: **Gerçekleştir** seçeneğini seçin, **Uygulayan**ı belirleyin ve **Talimatlar (isteğe bağlı)** ekleyin. Uygun API profilleri, Git'li ya da Git'siz ayrı bir kopyada Tablerond araçlarını isteyebilir.

Uygulayıcı çalışırken ve sonrasında **Sohbet** sekmesindeki **Değişiklikler** dalı gösterir. **Değişiklikleri incele** tam karşılaştırmayı gösterir. **Tüm farkları indir** onu kaydeder.

- **Dalı sakla**, ayrı dalda bir işleme kaydeder.
- **Çalışma klasörüne uygula**, değişiklikleri işlemeden çalışma klasörünüze getirir.
- **Sil**, ayrı değişiklikleri atar.

Bir sohbette ya da bir ekip üyesinin kartında **Çalışma kopyaları** bölümünü açın. Mevcut ve yeni UTF-8 dosyaları için göreli yolları listeleyin. Yazılabilir yolları ve araçları ayrı ayrı seçin. Git son işlemeyi kullanır ve yerel düzenlemeleri dışarıda bırakır. Alıcıyı, isteği ve önerilen işlemi kontrol edin. Kontroller sabit metin ya da JSON kuralları kullanır. Derleme, kaynak ZIP dosyası oluşturur. Uygulamadan veya dışa aktarmadan önce karşılaştırmanın her sayfasını inceleyin.

Git bir sorun bildirirse yeniden denemeden önce çalışma kopyasını inceleyin.

## Ekipler

**Ekipler → Yeni ekip** bölümünü açın. Bir **Mimar** seçin, **Hedef**i anlatın ve **Kabul ölçütleri · her satıra bir tane** alanına ölçütleri yazın. Görev atanmış katkıda bulunanları ya da **Bağımsız inceleme** için denetçileri ekleyin. Bir ekip **Bir tartışmadan** da başlayabilir: kayıtlı bir sohbetten UTF-8 dosyalarını, kararları ve metin eklerini seçin ve kopyalanan materyali gözden geçirin.

**Kadro ilkesi** altında **Sahip kadroyu onaylar** ya da **Mimar işe alabilir** seçeneğini seçin. Denetimli bir çalıştırmayla başlayın. **Gelişmiş izinler, sınırlar ve inceleme** altında izin verilen yolları ve yazanları listeleyin; örneğin S1. Düzenlemeler, testler ve ZIP derlemeleri için ayrı izinler verin. Paralel görevlere ayrı kopyalar verin. Ortak bir çağrı sınırı belirleyin.

**Hazırlığı kontrol et** hiçbir model çağrısı yapmaz. **İsteği önizle** tam istemi ve alıcıyı gösterir. **Bu isteği bir kez gönder** tek bir çağrıya izin verir. **Toplu iş çalıştır** birkaç isteğe süre, paralellik ve çağrı sınırlarıyla izin verir. Yerel ve bulut API profilleri günlük limitleri sohbetlerle paylaşır. CLI bağlantıları, gömülü eylemleri yalıtılana kadar bir ekipte çalışamaz. Protokol testinden önce alıcıyı kontrol edin. **Araç protokolünü kontrol et** tek kullanımlık girdi kullanır ve üç çağrıya mal olabilir.

Sahip olarak **Duraklat**abilir, bir üyeyi ya da dalı **Dondur**abilir, **Toplantı düzenle**yebilir, **Revizyon için iade et**ebilir veya **Raporu kabul et**ebilirsiniz. Bir soru ya da öneri, teslim edilmiş işi yerinde bırakır. Bir yönlendirme, etkilenen görevleri yeniden açar. **Yetkiyi değiştir**, çalışan bir ekibin ilkesini düzenler. Adayları karşılaştırın, testlerdeki değişiklikleri açıklayın ve seçilen sürümü doğrulayın. Gelecekteki karşılaştırmaları iyileştirmek için doğrulanmış kusurları kaydedin.

**Gözlemci** görevleri ve karar geçmişini gösterir. **Tahmin ve kullanım**, tahminleri kayıtlı kullanımdan ayırır; bir tahmin limiti asla artırmaz. **Gelen kutusu**, dikkatinizi gerektirenleri toplar. Raporu kabul etmek projenizi değiştirmez. Dosya aktarımını ayrıca onaylayın.

## Ekip kayıtları ve simülasyon

Kabul, yerel bir kontrol noktası oluşturur. Büyük kontrol noktaları birkaç parçadan oluşabilir. Yeniden başlattıktan sonra yarıda kalan denemeleri inceleyin ve devam etmeden önce **Denetimi al**ın. **Yeni çalıştırma**, kabulden ya da durdurmadan sonra yeniden başlatır; **Kadroyu kopyala** aynı üyelerle ayrı bir ekip başlatır.

**Ekip belleği**, sonraki çalıştırmalar için kararları ve becerileri saklar. **Kontrol noktaları ve yedekler** altında nelerin saklanacağını seçin. Yerel kontrol noktaları şifrelenmez. **Şifreli yedeği indir** en az 12 karakterlik bir parola ister; parolayı ayrıca saklayın. Pencerede ve sayfada alınan yedekler birbirinin yerine kullanılabilir. **Ayrı bir arşive aktar**, etkin ekibi değiştirmeden bir yedeği açar.

Demoda **Ekipler** sekmesindeki **Ekip simülasyonu**, model çağrısı yapmadan, sahte katılımcılarla tüm bir çalıştırmayı baştan sona gösterir.

## Sohbet kitaplığı

**Kitaplık** sekmesi sohbetleri Tablerond'dan, Codex'ten, Claude Code'dan, Gemini CLI'dan, Gemini Apps'ten (bir Takeout dışa aktarımı) ve Antigravity'den toplar. Tablerond kaynakları yalnızca okur.

**Kaynak bağla** önce bir önizleme gösterir. Projeleri seçip onaylayana kadar hiçbir şey eklenmez. Her kaynak için nasıl saklanacağını seçin: **Yalnızca dizin (kaynak gerektiğinde okunur)**, **Kopya (sabit anlık görüntü)** veya **Yansı (yenilenir, sürümlerle)**. **Bağlantıyı kes** önce sorar; **Yeniden bağla** bağlantıyı geri getirir.

**Projeye göre** ya da **Kaynağa göre** göz atın. Bir **Yeni klasör…** oluşturun; **Şuraya taşı…**, **Sabitle**, **Arşivle** veya **Çöp kutusuna taşı** seçeneklerini kullanın. Çöp kutusunda **Geri yükle**, **Tümünü geri yükle** ve **Çöp kutusunu boşalt…** vardır. **Ayrıntılar** proje, kaynak, tarihler, **Sürümler** ve **İlgili sohbetler** bilgisini gösterir. **Proje önerileri** ve **Gözden geçirilecek önerilen bağlantılar** kararınızı bekler.

**Kitaplıkta ara**, **Tam** aramayla sözcükleri bulur. **Anlam**, sözcükler farklı olsa bile ilgili konuşmaları bulur; yerel modele ihtiyaç duyar (İsteğe bağlı bileşenlere bakın). **İkisi de** ikisini birleştirir. **Arama dizinini güncelle** dizini yeniden oluşturur.

**Dışa aktar…**, bir sohbeti, klasörü, projeyi, kaynağı, arama sonuçlarını veya tüm kitaplığı **Web sayfası (HTML)**, **Markdown**, **JSON** veya **Taşınabilir arşiv** olarak kaydeder. **Amaç**, ne kadarının dahil edileceğini belirler: **Kendim için (her şey)**, **Paylaşım (yalnızca görünen metin)** veya **Devir (metin, kararlar, sonraki adım)**. Taşınabilir arşivin parolası olabilir. **Arşivi geri yükle…** önce arşivi kontrol eder, sonra yeni ya da mevcut projelere geri yükler. Değişmiş kopyalar için **Benimkini tut**, **İkisini de tut** veya **Yeni sürüm olarak ekle** seçeneğini seçin. **Bu geri yüklemeyi geri al** işlemi geri alır.

**Tablerond’da devam et…**, seçili sohbetleri bir sonraki sorunuzla birlikte duraklatılmış yeni bir sohbete dönüştürür. Eski mesajlar geçmiş olarak etiketlenir ve siz yazana kadar hiçbir şey gönderilmez. **Şurada aç…**, istemcinin desteğine bağlı olarak Codex'te, Claude Code'da, Antigravity'de, Gemini CLI'da veya Gemini Apps'te özgün konuşmayı, bir dalı ya da bağlamla yeni bir konuşmayı açma seçeneği sunar. Varsayılan olarak, bağlamı yapıştırmaya hazır, gönderilmemiş bir taslak açar; **İlk istek olarak gönder…** sizin onayınızı gerektirir.

## İsteğe bağlı bileşenler

Bazı özellikler ek yazılım gerektirir. **Ayarlar → İsteğe bağlı bileşenler** bölümünde ya da bir özelliğin istediği yerde **Kur** düğmesine bastığınızda Tablerond bunları kendisi indirir:

- Parola korumalı arşivler (yaklaşık 4 MB);
- Anlama göre arama, yalnızca bilgisayarınızda (yaklaşık 500 MB);
- Kaynaktan çalıştırdığınızda masaüstü penceresi (Qt) (yaklaşık 80 MB); indirilen sürümlerde zaten bulunur.

Dosyalar yalnızca sabitlenmiş kaynaklardan gelir ve kullanılmadan önce doğrulanır. Yarım kalan indirme kaldığı yerden devam eder ve durdurabilirsiniz. **Klasörden kur…** internet olmadan çalışır: kopyalanacak dosyaları görmek için `python run.py --components` komutunu çalıştırın. **Önceki sürüm** önceki sürüme döner, **Kaldır** bileşeni siler.

## Verileriniz nerede duruyor

Sohbetler projenin içindeki `.tablerond/` klasöründe durur. Bu klasörü Git'ten hariç tutun. Bir sohbeti silmek, klasörünü oradaki `.trash` klasörüne taşır. Taslaklar, anahtarlar, ayarlar ve ekipler uygulamanın veri klasöründe saklanır; nerede olduğunu **Tablerond hakkında** gösterir. O klasörü gizli tutun.

Bir projeyi listeden kaldırmak sohbetlerini durdurur ve dosyalarını korur. Tablerond kayıtlı sohbeti yerel olarak doğrulayamazsa geçmişi yine de okuyabilirsiniz. CLI katılımcıları yeni oturumlar başlatır ve web araması kapalıdır.

Taşınabilir bir kopyayı başka bir bilgisayara götürmeden önce Tablerond'u kapatın. Kayıtlı anahtarları yeniden girmeniz gerekebilir. Proje klasörleri ve modeller ayrıca taşınır.

## Bir şey ters giderse

- **Yanıt yok** — bekleyen bir istek, duraklatma, oturum açma veya limit olup olmadığına bakın.
- **CLI bulunamadı** — **Yeniden tara** düğmesine basın ya da programı **Göz at…** ile seçin.
- **Anahtara ulaşılamıyor** — sistem anahtar deposunun kilidini açın ve yeniden tarayın. Gerekirse anahtarı yeniden girin.
- **HTTP 401 veya 403** — sağlayıcıyı, bölgeyi ve kimlik bilgisini kontrol edin.
- **HTTP 429** — yeniden denemeden önce sağlayıcınızın hız ve harcama limitlerine bakın.
- **Pencere açılmıyor** — derleme bunun yerine tarayıcı sürümünü açar. Kaynaktan çalışıyorsanız masaüstü penceresini **İsteğe bağlı bileşenler** altından kurun ya da `--browser` kullanın.
- **Sayfa kilitli** — Tablerond'u başlatıcısından yeniden açın. Özel başlatma bağlantısını kendinize saklayın.
