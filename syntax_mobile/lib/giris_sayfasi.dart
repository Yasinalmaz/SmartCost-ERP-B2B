import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'api.dart';
import 'ortak.dart';
import 'tema.dart';

/// Müşteri portalı girişi (http://localhost:5000/). Yönetici girişi ayrı adrestedir: /#/yonetim
class GirisSayfasi extends StatefulWidget {
  const GirisSayfasi({super.key});

  @override
  State<GirisSayfasi> createState() => _GirisSayfasiState();
}

class _GirisSayfasiState extends State<GirisSayfasi> {
  final _form = GlobalKey<FormState>();
  final _eposta = TextEditingController();
  final _sifre = TextEditingController();
  final _adSoyad = TextEditingController();
  final _firma = TextEditingController();
  final _kod = TextEditingController();
  bool _kayitModu = false;
  bool _sifreGizli = true;
  bool _bekliyor = false;

  // e-posta doğrulama adımı
  bool _kodAsamasi = false;
  bool _demoKod = false;
  String _kodEposta = '';
  int _gecerlilikDk = 10;
  int _geriSayim = 0;
  Timer? _sayac;

  @override
  void dispose() {
    _sayac?.cancel();
    for (final c in [_eposta, _sifre, _adSoyad, _firma, _kod]) {
      c.dispose();
    }
    super.dispose();
  }

  void _sayaciBaslat(int saniye) {
    _sayac?.cancel();
    _geriSayim = saniye;
    _sayac = Timer.periodic(const Duration(seconds: 1), (t) {
      if (!mounted) {
        t.cancel();
        return;
      }
      setState(() => _geriSayim--);
      if (_geriSayim <= 0) t.cancel();
    });
  }

  /// Kayıt 1. adım: kodu e-postaya gönderir ve kod giriş ekranına geçer.
  Future<void> _koduGonder() async {
    final sonuc = await Api.kayitKoduGonder(
      eposta: _eposta.text.trim(),
      sifre: _sifre.text,
      adSoyad: _adSoyad.text.trim(),
      firma: _firma.text.trim(),
    );
    if (!mounted) return;
    setState(() {
      _kodAsamasi = true;
      _demoKod = sonuc['demo'] == true;
      _kodEposta = sonuc['eposta'] as String;
      _gecerlilikDk = (sonuc['gecerlilik_dk'] as num?)?.toInt() ?? 10;
      _kod.clear();
    });
    _sayaciBaslat((sonuc['tekrar_bekleme_sn'] as num?)?.toInt() ?? 60);
    bildir(context, _demoKod ? 'Demo modu: doğrulama kodu backend terminaline yazıldı.' : 'Doğrulama kodu $_kodEposta adresine gönderildi.');
  }

  Future<void> _tekrarGonder() async {
    setState(() => _bekliyor = true);
    try {
      await _koduGonder();
    } on ApiHata catch (e) {
      if (mounted) bildir(context, e.mesaj, hata: true);
    } finally {
      if (mounted) setState(() => _bekliyor = false);
    }
  }

  /// Kayıt 2. adım: kod doğrulanınca hesap oluşur ve oturum açılır.
  Future<void> _dogrula() async {
    if (_bekliyor) return;
    if (_kod.text.length != 6) {
      bildir(context, 'Lütfen 6 haneli kodu girin.', hata: true);
      return;
    }
    setState(() => _bekliyor = true);
    try {
      await Api.kayitDogrula(_kodEposta, _kod.text);
    } on ApiHata catch (e) {
      if (mounted) {
        bildir(context, e.mesaj, hata: true);
        _kod.clear();
      }
    } finally {
      if (mounted) setState(() => _bekliyor = false);
    }
  }

  Future<void> _gonder() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _bekliyor = true);
    try {
      if (_kayitModu) {
        await _koduGonder();
      } else {
        await Api.girisYap(_eposta.text.trim(), _sifre.text);
      }
    } on ApiHata catch (e) {
      if (mounted) bildir(context, e.mesaj, hata: true);
    } finally {
      if (mounted) setState(() => _bekliyor = false);
    }
  }

  void _demoDoldur(String eposta, String sifre) {
    setState(() {
      _kayitModu = false;
      _kodAsamasi = false;
    });
    _eposta.text = eposta;
    _sifre.text = sifre;
  }

  @override
  Widget build(BuildContext context) {
    final genis = MediaQuery.sizeOf(context).width >= 980;
    return Scaffold(
      backgroundColor: Colors.white,
      body: Row(children: [
        if (genis) const Expanded(flex: 5, child: _TanitimPaneli()),
        Expanded(
          flex: 4,
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(32),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 420),
                child: _formIcerigi(context, genis),
              ),
            ),
          ),
        ),
      ]),
    );
  }

  Widget _formIcerigi(BuildContext context, bool genis) {
    if (_kayitModu && _kodAsamasi) return _kodIcerigi(context, genis);
    return Form(
      key: _form,
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (!genis) ...[const _Logo(koyu: true), const SizedBox(height: 32)],
        Text(
          _kayitModu ? 'Kurumsal hesap oluşturun' : 'Tekrar hoş geldiniz',
          style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w700, color: lacivert),
        ),
        const SizedBox(height: 6),
        Text(
          _kayitModu
              ? 'Firmanız adına toplu sipariş ve teklif almak için kayıt olun.'
              : 'Hesabınıza giriş yaparak sipariş ve tekliflerinizi yönetin.',
          style: const TextStyle(color: gri),
        ),
        const SizedBox(height: 28),
        if (_kayitModu) ...[
          TextFormField(
            controller: _adSoyad,
            decoration: const InputDecoration(labelText: 'Ad Soyad', prefixIcon: Icon(Icons.person_outline)),
            validator: (v) => (v ?? '').trim().isEmpty ? 'Ad soyad gerekli' : null,
          ),
          const SizedBox(height: 14),
          TextFormField(
            controller: _firma,
            decoration: const InputDecoration(labelText: 'Firma unvanı', prefixIcon: Icon(Icons.apartment_outlined)),
            validator: (v) => (v ?? '').trim().isEmpty ? 'Firma unvanı gerekli' : null,
          ),
          const SizedBox(height: 14),
        ],
        TextFormField(
          controller: _eposta,
          keyboardType: TextInputType.emailAddress,
          decoration: const InputDecoration(labelText: 'E-posta', prefixIcon: Icon(Icons.mail_outline)),
          validator: (v) => (v ?? '').contains('@') ? null : 'Geçerli bir e-posta girin',
        ),
        const SizedBox(height: 14),
        TextFormField(
          controller: _sifre,
          obscureText: _sifreGizli,
          onFieldSubmitted: (_) => _gonder(),
          decoration: InputDecoration(
            labelText: 'Şifre',
            prefixIcon: const Icon(Icons.lock_outline),
            suffixIcon: IconButton(
              icon: Icon(_sifreGizli ? Icons.visibility_outlined : Icons.visibility_off_outlined),
              onPressed: () => setState(() => _sifreGizli = !_sifreGizli),
            ),
          ),
          validator: (v) => (v ?? '').length < (_kayitModu ? 6 : 1) ? 'Şifre en az 6 karakter olmalı' : null,
        ),
        const SizedBox(height: 22),
        FilledButton(
          onPressed: _bekliyor ? null : _gonder,
          child: _bekliyor
              ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
              : Text(_kayitModu ? 'Doğrulama Kodu Gönder' : 'Giriş Yap'),
        ),
        const SizedBox(height: 12),
        Row(mainAxisAlignment: MainAxisAlignment.center, children: [
          Text(_kayitModu ? 'Zaten hesabınız var mı?' : 'Hesabınız yok mu?', style: const TextStyle(color: gri)),
          TextButton(
            onPressed: () => setState(() {
              _kayitModu = !_kayitModu;
              _kodAsamasi = false;
            }),
            child: Text(_kayitModu ? 'Giriş yapın' : 'Kurumsal kayıt'),
          ),
        ]),
        const SizedBox(height: 20),
        const Divider(),
        const SizedBox(height: 16),
        const Text('Demo hesap', style: TextStyle(color: gri, fontSize: 12, fontWeight: FontWeight.w600)),
        const SizedBox(height: 10),
        _DemoKarti(
          ikon: Icons.storefront_outlined,
          baslik: 'Müşteri',
          alt: 'Yıldız Otelcilik · satinalma@yildizotel.com',
          tiklandi: () => _demoDoldur('satinalma@yildizotel.com', '123456'),
        ),
      ]),
    );
  }

  Widget _kodIcerigi(BuildContext context, bool genis) {
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (!genis) ...[const _Logo(koyu: true), const SizedBox(height: 32)],
      Align(
        alignment: Alignment.centerLeft,
        child: Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(color: vurgu.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(12)),
          child: const Icon(Icons.mark_email_read_outlined, color: vurgu, size: 28),
        ),
      ),
      const SizedBox(height: 18),
      Text(
        'E-postanızı doğrulayın',
        style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w700, color: lacivert),
      ),
      const SizedBox(height: 6),
      Text.rich(
        TextSpan(style: const TextStyle(color: gri, height: 1.45), children: [
          TextSpan(text: _kodEposta, style: const TextStyle(color: lacivert, fontWeight: FontWeight.w600)),
          TextSpan(text: ' adresine 6 haneli bir doğrulama kodu gönderdik. Kod $_gecerlilikDk dakika geçerlidir.'),
        ]),
      ),
      if (_demoKod) ...[
        const SizedBox(height: 14),
        Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: sari.withValues(alpha: 0.10),
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: sari.withValues(alpha: 0.4)),
          ),
          child: const Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Icon(Icons.info_outline, color: sari, size: 18),
            SizedBox(width: 8),
            Expanded(
              child: Text(
                'Demo modu: e-posta servisi ayarlanmadığı için kod backend terminaline yazıldı.',
                style: TextStyle(fontSize: 12.5),
              ),
            ),
          ]),
        ),
      ],
      const SizedBox(height: 24),
      TextField(
        controller: _kod,
        autofocus: true,
        textAlign: TextAlign.center,
        keyboardType: TextInputType.number,
        maxLength: 6,
        inputFormatters: [FilteringTextInputFormatter.digitsOnly],
        style: const TextStyle(fontSize: 30, fontWeight: FontWeight.w700, letterSpacing: 14, color: lacivert),
        decoration: const InputDecoration(counterText: '', hintText: '••••••'),
        onChanged: (v) {
          if (v.length == 6) _dogrula();
        },
        onSubmitted: (_) => _dogrula(),
      ),
      const SizedBox(height: 18),
      FilledButton(
        onPressed: _bekliyor ? null : _dogrula,
        child: _bekliyor
            ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
            : const Text('Doğrula ve Hesabı Oluştur'),
      ),
      const SizedBox(height: 12),
      Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
        TextButton.icon(
          onPressed: _bekliyor ? null : () => setState(() => _kodAsamasi = false),
          icon: const Icon(Icons.arrow_back, size: 18),
          label: const Text('Bilgileri düzenle'),
        ),
        TextButton(
          onPressed: (_bekliyor || _geriSayim > 0) ? null : _tekrarGonder,
          child: Text(_geriSayim > 0 ? 'Tekrar gönder ($_geriSayim sn)' : 'Kodu tekrar gönder'),
        ),
      ]),
    ]);
  }
}

class _DemoKarti extends StatelessWidget {
  const _DemoKarti({required this.ikon, required this.baslik, required this.alt, required this.tiklandi});
  final IconData ikon;
  final String baslik;
  final String alt;
  final VoidCallback tiklandi;

  @override
  Widget build(BuildContext context) {
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: tiklandi,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(children: [
            Icon(ikon, color: lacivert),
            const SizedBox(width: 10),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(baslik, style: const TextStyle(fontWeight: FontWeight.w600)),
                Text(alt, style: const TextStyle(color: gri, fontSize: 12)),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}

class _Logo extends StatelessWidget {
  const _Logo({this.koyu = false});
  final bool koyu;

  @override
  Widget build(BuildContext context) {
    final renk = koyu ? lacivert : Colors.white;
    return Row(mainAxisSize: MainAxisSize.min, children: [
      Container(
        padding: const EdgeInsets.all(8),
        decoration: BoxDecoration(color: vurgu, borderRadius: BorderRadius.circular(10)),
        child: const Icon(Icons.bolt, color: Colors.white),
      ),
      const SizedBox(width: 10),
      Text('SmartCost', style: TextStyle(color: renk, fontSize: 22, fontWeight: FontWeight.w800)),
      const SizedBox(width: 6),
      Text('B2B', style: TextStyle(color: renk.withValues(alpha: 0.6), fontSize: 22, fontWeight: FontWeight.w300)),
    ]);
  }
}

class _TanitimPaneli extends StatelessWidget {
  const _TanitimPaneli();

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [lacivert, lacivertAcik],
        ),
      ),
      padding: const EdgeInsets.all(56),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const _Logo(),
        const Spacer(),
        const Text(
          'Toplu siparişiniz,\nsaniyeler içinde resmi teklif.',
          style: TextStyle(color: Colors.white, fontSize: 40, height: 1.15, fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 18),
        Text(
          'Otel, yurt ve kurumsal müşteriler için yatak, baza ve ev tekstili tedarik portalı. '
          'Satış asistanıyla konuşun; özel üretim fiyatını yapay zekâ çıkarsın.',
          style: TextStyle(color: Colors.white.withValues(alpha: 0.75), fontSize: 16, height: 1.5),
        ),
        const SizedBox(height: 36),
        const _Ozellik(Icons.auto_graph, 'Yapay zekâ fiyat tahmini', 'Geçmiş işlerden öğrenen, açıklanabilir fiyat'),
        const _Ozellik(Icons.inventory_2_outlined, 'Anlık stok kontrolü', '1.400+ ürün, gerçek zamanlı stok'),
        const _Ozellik(Icons.picture_as_pdf_outlined, 'Resmi PDF teklif', 'Seri numaralı, şeffaf maliyet dökümü'),
        const Spacer(),
        Text('© 2026 SmartCost · İstanbul Gedik Üniversitesi',
            style: TextStyle(color: Colors.white.withValues(alpha: 0.5), fontSize: 12)),
      ]),
    );
  }
}

class _Ozellik extends StatelessWidget {
  const _Ozellik(this.ikon, this.baslik, this.aciklama);
  final IconData ikon;
  final String baslik;
  final String aciklama;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 18),
      child: Row(children: [
        Container(
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(
            color: Colors.white.withValues(alpha: 0.1),
            borderRadius: BorderRadius.circular(10),
          ),
          child: Icon(ikon, color: vurgu),
        ),
        const SizedBox(width: 14),
        Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(baslik, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w600, fontSize: 15)),
          Text(aciklama, style: TextStyle(color: Colors.white.withValues(alpha: 0.65))),
        ]),
      ]),
    );
  }
}
