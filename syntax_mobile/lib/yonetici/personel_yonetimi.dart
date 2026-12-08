import 'package:flutter/material.dart';

import '../api.dart';
import '../ortak.dart';
import '../tema.dart';

/// Yönetici: yönetim paneline erişebilen yetkili personeli ekler, pasifleştirir veya yeniden etkinleştirir.
class PersonelYonetimi extends StatefulWidget {
  const PersonelYonetimi({super.key});

  @override
  State<PersonelYonetimi> createState() => _PersonelYonetimiState();
}

class _PersonelYonetimiState extends State<PersonelYonetimi> {
  late Future<List<dynamic>> _liste;

  @override
  void initState() {
    super.initState();
    _yukle();
  }

  void _yukle() {
    _liste = Api.get('/admin/personel').then((v) => v as List<dynamic>);
  }

  Future<void> _ekle() async {
    final eklendi = await showDialog<bool>(context: context, builder: (_) => const _PersonelEkleDialog());
    if (eklendi == true && mounted) setState(_yukle);
  }

  Future<void> _durumDegistir(Map<String, dynamic> p) async {
    final aktif = p['aktif'] == true;
    final emin = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text(aktif ? 'Yetki kaldırılsın mı?' : 'Yetki yeniden verilsin mi?'),
        content: Text(aktif
            ? '${p['ad_soyad']} (${p['eposta']}) yönetim paneline artık giriş yapamayacak. Açık oturumu da hemen kapanır.'
            : '${p['ad_soyad']} (${p['eposta']}) yönetim paneline yeniden giriş yapabilecek.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Vazgeç')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: aktif ? kirmizi : yesil),
            onPressed: () => Navigator.pop(c, true),
            child: Text(aktif ? 'Yetkiyi Kaldır' : 'Yetki Ver'),
          ),
        ],
      ),
    );
    if (emin != true) return;
    try {
      await Api.patch('/admin/personel/${p['id']}', {'aktif': !aktif});
      if (!mounted) return;
      bildir(context, aktif ? '${p['ad_soyad']} pasifleştirildi' : '${p['ad_soyad']} yeniden yetkilendirildi');
      setState(_yukle);
    } on ApiHata catch (e) {
      if (mounted) bildir(context, e.mesaj, hata: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListView(padding: const EdgeInsets.all(28), children: [
      BolumBasligi(
        'Yetkili personel',
        alt: 'Yönetim paneline yalnızca buradaki aktif hesaplar giriş yapabilir.',
        sag: FilledButton.icon(
          onPressed: _ekle,
          icon: const Icon(Icons.person_add_alt_1),
          label: const Text('Yeni Yönetici Ekle'),
        ),
      ),
      const SizedBox(height: 8),
      FutureBuilder<List<dynamic>>(
        future: _liste,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) return const Yukleniyor();
          if (snap.hasError) return HataGorunumu(hata: snap.error, tekrarDene: () => setState(_yukle));
          final liste = snap.data!.cast<Map<String, dynamic>>();
          return Card(
            clipBehavior: Clip.antiAlias,
            child: LayoutBuilder(builder: (context, c) {
              return SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: ConstrainedBox(
                  constraints: BoxConstraints(minWidth: c.maxWidth),
                  child: DataTable(
                    headingRowColor: const WidgetStatePropertyAll(zemin),
                    headingTextStyle: const TextStyle(color: gri, fontWeight: FontWeight.w700, fontSize: 12.5),
                    dataRowMinHeight: 56,
                    dataRowMaxHeight: 64,
                    columns: const [
                      DataColumn(label: Text('AD SOYAD')),
                      DataColumn(label: Text('E-POSTA')),
                      DataColumn(label: Text('EKLENME')),
                      DataColumn(label: Text('DURUM')),
                      DataColumn(label: Text('İŞLEM')),
                    ],
                    rows: [
                      for (final p in liste)
                        DataRow(cells: [
                          DataCell(Row(mainAxisSize: MainAxisSize.min, children: [
                            CircleAvatar(
                              radius: 15,
                              backgroundColor: lacivert,
                              child: Text('${p['ad_soyad']}'.isEmpty ? '?' : '${p['ad_soyad']}'[0].toUpperCase(),
                                  style: const TextStyle(color: Colors.white, fontSize: 13, fontWeight: FontWeight.w700)),
                            ),
                            const SizedBox(width: 10),
                            Text('${p['ad_soyad']}', style: const TextStyle(fontWeight: FontWeight.w600)),
                            if (p['ben'] == true) ...[
                              const SizedBox(width: 8),
                              const Rozet('Siz', renk: Color(0xFF2563EB)),
                            ],
                          ])),
                          DataCell(Text('${p['eposta']}')),
                          DataCell(Text(p['kayit_tarihi'] == null ? '—' : tarihBicim(p['kayit_tarihi'] as String, saat: false))),
                          DataCell(p['aktif'] == true
                              ? const Rozet('Aktif', renk: yesil, ikon: Icons.verified_user_outlined)
                              : const Rozet('Pasif', renk: kirmizi, ikon: Icons.block)),
                          DataCell(p['ben'] == true
                              ? const Text('—', style: TextStyle(color: gri))
                              : TextButton.icon(
                                  style: TextButton.styleFrom(foregroundColor: p['aktif'] == true ? kirmizi : yesil),
                                  onPressed: () => _durumDegistir(p),
                                  icon: Icon(p['aktif'] == true ? Icons.person_off_outlined : Icons.person_outline, size: 18),
                                  label: Text(p['aktif'] == true ? 'Yetkiyi kaldır' : 'Yetki ver'),
                                )),
                        ]),
                    ],
                  ),
                ),
              );
            }),
          );
        },
      ),
      const SizedBox(height: 16),
      Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(12), border: Border.all(color: cizgi)),
        child: const Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(Icons.info_outline, color: gri, size: 20),
          SizedBox(width: 10),
          Expanded(
            child: Text(
              'Yeni yöneticiler yönetim paneli giriş adresinden (/#/yonetim) e-posta ve verdiğiniz geçici şifreyle giriş yapar. '
              'Kendi hesabınızı pasifleştiremezsiniz ve sistemde her zaman en az bir aktif yönetici kalır. '
              'Pasifleştirilen personelin açık oturumu hemen sonlanır.',
              style: TextStyle(color: gri, height: 1.45),
            ),
          ),
        ]),
      ),
    ]);
  }
}

class _PersonelEkleDialog extends StatefulWidget {
  const _PersonelEkleDialog();

  @override
  State<_PersonelEkleDialog> createState() => _PersonelEkleDialogState();
}

class _PersonelEkleDialogState extends State<_PersonelEkleDialog> {
  final _form = GlobalKey<FormState>();
  final _ad = TextEditingController();
  final _eposta = TextEditingController();
  final _sifre = TextEditingController();
  final _sifre2 = TextEditingController();
  bool _bekliyor = false;
  bool _gizli = true;

  @override
  void dispose() {
    for (final c in [_ad, _eposta, _sifre, _sifre2]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _kaydet() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _bekliyor = true);
    try {
      await Api.post('/admin/personel', {'ad_soyad': _ad.text.trim(), 'eposta': _eposta.text.trim(), 'sifre': _sifre.text});
      if (!mounted) return;
      bildir(context, '${_ad.text.trim()} yönetici olarak eklendi');
      Navigator.pop(context, true);
    } on ApiHata catch (e) {
      if (mounted) bildir(context, e.mesaj, hata: true);
    } finally {
      if (mounted) setState(() => _bekliyor = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Yeni yönetici ekle'),
      content: SizedBox(
        width: 420,
        child: Form(
          key: _form,
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            TextFormField(
              controller: _ad,
              decoration: const InputDecoration(labelText: 'Ad Soyad', prefixIcon: Icon(Icons.person_outline)),
              validator: (v) => (v ?? '').trim().isEmpty ? 'Ad soyad gerekli' : null,
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _eposta,
              keyboardType: TextInputType.emailAddress,
              decoration: const InputDecoration(labelText: 'Kurumsal e-posta', prefixIcon: Icon(Icons.badge_outlined)),
              validator: (v) => (v ?? '').contains('@') ? null : 'Geçerli bir e-posta girin',
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _sifre,
              obscureText: _gizli,
              decoration: InputDecoration(
                labelText: 'Geçici şifre (en az 8 karakter)',
                prefixIcon: const Icon(Icons.key_outlined),
                suffixIcon: IconButton(
                  icon: Icon(_gizli ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                  onPressed: () => setState(() => _gizli = !_gizli),
                ),
              ),
              validator: (v) => (v ?? '').length < 8 ? 'Şifre en az 8 karakter olmalı' : null,
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _sifre2,
              obscureText: _gizli,
              decoration: const InputDecoration(labelText: 'Şifre tekrar', prefixIcon: Icon(Icons.key_outlined)),
              validator: (v) => v != _sifre.text ? 'Şifreler eşleşmiyor' : null,
            ),
          ]),
        ),
      ),
      actions: [
        TextButton(onPressed: _bekliyor ? null : () => Navigator.pop(context, false), child: const Text('Vazgeç')),
        FilledButton(
          onPressed: _bekliyor ? null : _kaydet,
          child: _bekliyor
              ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
              : const Text('Yönetici Ekle'),
        ),
      ],
    );
  }
}
