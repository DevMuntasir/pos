import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import 'main.dart';
import 'models.dart';
import 'store.dart';
import 'widgets.dart';
import 'fast_sale.dart';
import 'operations.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key, required this.store});
  final PosStore store;
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final site = TextEditingController(
    text: const String.fromEnvironment('PHARMACY_URL'),
  );
  final user = TextEditingController();
  final password = TextEditingController();
  bool busy = false, obscure = true;
  String? error;
  @override
  void dispose() {
    site.dispose();
    user.dispose();
    password.dispose();
    super.dispose();
  }

  Future<void> login() async {
    if (busy) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await widget.store.login(site.text, user.text, password.text);
      await widget.store.restoreCart();
    } catch (e) {
      if (mounted) setState(() => error = cleanError(e));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: LayoutBuilder(
        builder: (context, size) => Row(
          children: [
            if (size.maxWidth > 900)
              Expanded(
                child: Container(
                  color: const Color(0xFFE8F2EF),
                  padding: const EdgeInsets.all(64),
                  child: const Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Brand(),
                      SizedBox(height: 72),
                      Icon(
                        Icons.local_pharmacy_outlined,
                        size: 100,
                        color: teal,
                      ),
                      SizedBox(height: 32),
                      Text(
                        'A calmer counter.\nBetter care.',
                        style: TextStyle(
                          fontSize: 48,
                          height: 1.13,
                          fontWeight: FontWeight.w800,
                          letterSpacing: -2,
                        ),
                      ),
                      SizedBox(height: 24),
                      Text(
                        'Your medicines, customers and sales.\nOne simple workspace, connected to ERPNext.',
                        style: TextStyle(
                          fontSize: 17,
                          height: 1.6,
                          color: muted,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            Expanded(
              child: Center(
                child: SingleChildScrollView(
                  padding: const EdgeInsets.all(28),
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 420),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        const Brand(),
                        const SizedBox(height: 44),
                        const Text(
                          'Welcome back',
                          style: TextStyle(
                            fontSize: 32,
                            fontWeight: FontWeight.w800,
                            letterSpacing: -1,
                          ),
                        ),
                        const SizedBox(height: 8),
                        const Text(
                          'Sign in to your pharmacy counter.',
                          style: TextStyle(color: muted, fontSize: 16),
                        ),
                        const SizedBox(height: 32),
                        TextField(
                          controller: site,
                          keyboardType: TextInputType.url,
                          autocorrect: false,
                          decoration: const InputDecoration(
                            labelText: 'Pharmacy site URL',
                            hintText: 'https://your-shop.example.com',
                            prefixIcon: Icon(Icons.storefront_outlined),
                          ),
                        ),
                        const SizedBox(height: 18),
                        TextField(
                          controller: user,
                          keyboardType: TextInputType.emailAddress,
                          autocorrect: false,
                          decoration: const InputDecoration(
                            labelText: 'Email or username',
                            prefixIcon: Icon(Icons.person_outline),
                          ),
                        ),
                        const SizedBox(height: 18),
                        TextField(
                          controller: password,
                          obscureText: obscure,
                          onSubmitted: (_) => login(),
                          decoration: InputDecoration(
                            labelText: 'Password',
                            prefixIcon: const Icon(Icons.lock_outline),
                            suffixIcon: IconButton(
                              onPressed: () =>
                                  setState(() => obscure = !obscure),
                              icon: Icon(
                                obscure
                                    ? Icons.visibility_outlined
                                    : Icons.visibility_off_outlined,
                              ),
                            ),
                          ),
                        ),
                        if (error != null)
                          Padding(
                            padding: const EdgeInsets.only(top: 16),
                            child: Text(
                              error!,
                              style: const TextStyle(color: Colors.red),
                            ),
                          ),
                        const SizedBox(height: 26),
                        FilledButton(
                          onPressed: busy ? null : login,
                          child: busy
                              ? const SizedBox(
                                  width: 22,
                                  height: 22,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                  ),
                                )
                              : const Text('Sign in to counter'),
                        ),
                        const SizedBox(height: 16),
                        TextButton(
                          onPressed: busy ? null : widget.store.startDemo,
                          child: const Text('Explore the demo'),
                        ),
                        const SizedBox(height: 28),
                        const Text(
                          'Your pharmacy’s permissions and subscription apply.\nDemo sales never reach ERPNext.',
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            color: muted,
                            fontSize: 12,
                            height: 1.6,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    ),
  );
}

class PosShell extends StatefulWidget {
  const PosShell({super.key, required this.store});
  final PosStore store;
  @override
  State<PosShell> createState() => _PosShellState();
}

class _PosShellState extends State<PosShell> {
  int page = 0;
  PosStore get s => widget.store;
  void navigate(int index) {
    if (s.submitting || s.pendingScans > 0) {
      toast(context, "Finishing this sale?");
      return;
    }
    setState(() => page = index);
    if (index == 1) {
      s.loadSales().catchError((Object e) {
        if (mounted) toast(context, e);
      });
    }
  }

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, constraints) {
      final desktop = constraints.maxWidth >= 1000;
      return Scaffold(
        body: SafeArea(
          child: Row(
            children: [
              if (desktop)
                Container(
                  width: 216,
                  decoration: const BoxDecoration(
                    color: Colors.white,
                    border: Border(right: BorderSide(color: border)),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 16,
                      vertical: 26,
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        const Brand(),
                        const SizedBox(height: 42),
                        const Padding(
                          padding: EdgeInsets.only(left: 12, bottom: 12),
                          child: Text(
                            'WORKSPACE',
                            style: TextStyle(
                              color: muted,
                              fontSize: 10,
                              letterSpacing: 1.6,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                        for (final (i, icon, title) in [
                          (
                            0,
                            Icons.grid_view_rounded,
                            s.tr('New sale', 'নতুন বিক্রি'),
                          ),
                          (
                            1,
                            Icons.receipt_long_outlined,
                            s.tr('Sales history', 'বিক্রির ইতিহাস'),
                          ),
                          (
                            2,
                            Icons.cloud_sync_outlined,
                            s.tr('Sync & drafts', 'সিঙ্ক ও ড্রাফট'),
                          ),
                          (3, Icons.tune_rounded, s.tr('Counter', 'কাউন্টার')),
                        ])
                          Padding(
                            padding: const EdgeInsets.only(bottom: 8),
                            child: Material(
                              color: Colors.transparent,
                              child: ListTile(
                                selected: page == i,
                                selectedColor: teal,
                                selectedTileColor: const Color(0xFFE8F4F0),
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(12),
                                ),
                                leading: Icon(icon, size: 21),
                                title: Text(
                                  title,
                                  style: const TextStyle(
                                    fontSize: 14,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                                onTap: () => navigate(i),
                              ),
                            ),
                          ),
                        const Spacer(),
                        Container(
                          padding: const EdgeInsets.all(14),
                          decoration: BoxDecoration(
                            color: canvas,
                            borderRadius: BorderRadius.circular(14),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Icon(
                                Icons.verified_user_outlined,
                                color: teal,
                              ),
                              const SizedBox(height: 10),
                              const Text(
                                'Connected to ERPNext',
                                style: TextStyle(
                                  fontWeight: FontWeight.w700,
                                  fontSize: 12,
                                ),
                              ),
                              const SizedBox(height: 5),
                              Text(
                                s.demo
                                    ? 'Demo workspace'
                                    : 'Your pharmacy. Your records.',
                                style: const TextStyle(
                                  fontSize: 11,
                                  color: muted,
                                ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(height: 20),
                        Text(
                          '${s.session?['full_name'] ?? s.session?['user']}',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontWeight: FontWeight.w600),
                        ),
                        Text(
                          s.pharmacist ? 'Pharmacist' : 'Cashier',
                          style: const TextStyle(fontSize: 12, color: muted),
                        ),
                      ],
                    ),
                  ),
                ),
              Expanded(
                child: Column(
                  children: [
                    Padding(
                      padding: EdgeInsets.fromLTRB(
                        desktop ? 28 : 18,
                        16,
                        18,
                        12,
                      ),
                      child: Row(
                        children: [
                          if (!desktop) ...[
                            const Brand(compact: true),
                            const SizedBox(width: 12),
                          ],
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  '${s.profile?['company'] ?? 'Choose a counter'}',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w700,
                                    fontSize: 16,
                                  ),
                                ),
                                const SizedBox(height: 3),
                                Text(
                                  '${s.profile?['name'] ?? ''}',
                                  style: const TextStyle(
                                    color: muted,
                                    fontSize: 12,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          Pill(
                            label: s.demo
                                ? 'DEMO'
                                : s.offline
                                ? s.tr('Offline', 'অফলাইন')
                                : s.tr('Online', 'অনলাইন'),
                            color: s.offline ? Colors.orange.shade800 : teal,
                            icon: Icons.circle,
                          ),
                          const SizedBox(width: 8),
                          IconButton(
                            tooltip: 'বাংলা / English',
                            onPressed: () {
                              s.bangla = !s.bangla;
                              s.changed();
                            },
                            icon: const Icon(Icons.translate, size: 21),
                          ),
                        ],
                      ),
                    ),
                    if (s.demo)
                      banner(
                        'DEMO · Sample medicines and sales. No changes to your ERPNext.',
                      ),
                    if (s.offline)
                      banner(
                        'Offline · Stock may have changed. Pending requests need server acceptance before fulfilment.',
                      ),
                    const Divider(height: 1),
                    Expanded(
                      child: s.profile == null
                          ? emptyState(
                              Icons.storefront_outlined,
                              'No assigned counter',
                              'Ask your manager to assign your user to a POS Profile.',
                            )
                          : switch (page) {
                              0 => FastSaleView(store: s),
                              1 => SalesView(store: s),
                              2 => SyncView(store: s),
                              _ => CounterView(store: s),
                            },
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        bottomNavigationBar: desktop
            ? null
            : NavigationBar(
                selectedIndex: page,
                onDestinationSelected: navigate,
                backgroundColor: Colors.white,
                indicatorColor: const Color(0xFFDFF0E9),
                destinations: [
                  NavigationDestination(
                    icon: const Icon(Icons.grid_view_outlined),
                    selectedIcon: const Icon(Icons.grid_view_rounded),
                    label: s.tr('Sell', 'বিক্রি'),
                  ),
                  NavigationDestination(
                    icon: const Icon(Icons.receipt_long_outlined),
                    label: s.tr('Sales', 'ইতিহাস'),
                  ),
                  NavigationDestination(
                    icon: Badge(
                      isLabelVisible: s.outbox.isNotEmpty,
                      label: Text('${s.outbox.length}'),
                      child: const Icon(Icons.cloud_sync_outlined),
                    ),
                    label: s.tr('Sync', 'সিঙ্ক'),
                  ),
                  NavigationDestination(
                    icon: const Icon(Icons.tune_rounded),
                    label: s.tr('Counter', 'কাউন্টার'),
                  ),
                ],
              ),
      );
    },
  );
  Widget banner(String text) => Container(
    width: double.infinity,
    color: const Color(0xFFFFF5DE),
    padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
    child: Text(
      text,
      style: const TextStyle(fontSize: 12, color: Color(0xFF805F15)),
    ),
  );
}

class CounterView extends StatelessWidget {
  const CounterView({super.key, required this.store});
  final PosStore store;
  @override
  Widget build(BuildContext context) {
    final s = store;
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Text(
          s.tr('Your counter', 'আপনার কাউন্টার'),
          style: const TextStyle(fontSize: 27, fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 24),
        Card(
          elevation: 0,
          child: Column(
            children: [
              ListTile(
                leading: const Icon(Icons.person_outline, color: teal),
                title: Text('${s.session?['full_name'] ?? s.session?['user']}'),
                subtitle: Text(s.pharmacist ? 'Pharmacist' : 'Cashier'),
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.storefront_outlined, color: teal),
                title: Text('${s.profile?['name']}'),
                subtitle: Text('${s.profile?['company']}'),
                trailing: const Icon(Icons.expand_more),
                onTap: s.demo
                    ? null
                    : () async {
                        final profiles = (s.session!['profiles'] as List)
                            .map((p) => Json.from(p))
                            .toList();
                        final selected = await showModalBottomSheet<Json>(
                          context: context,
                          showDragHandle: true,
                          builder: (ctx) => ListView(
                            shrinkWrap: true,
                            children: profiles
                                .map(
                                  (p) => ListTile(
                                    title: Text(p['name']),
                                    subtitle: Text(p['company']),
                                    onTap: () => Navigator.pop(ctx, p),
                                  ),
                                )
                                .toList(),
                          ),
                        );
                        if (selected != null) await s.selectProfile(selected);
                      },
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        Card(
          elevation: 0,
          child: ListTile(
            leading: Icon(
              s.hasShift ? Icons.lock_open_outlined : Icons.lock_outline,
              color: teal,
            ),
            title: Text(s.hasShift ? 'Shift is open' : 'Shift is closed'),
            subtitle: Text(
              '${s.profile?['opening_entry'] ?? 'Open your cash drawer to begin selling.'}',
            ),
            trailing: TextButton(
              onPressed: () => shiftDialog(context, s, closing: s.hasShift),
              child: Text(s.hasShift ? 'Close shift' : 'Open shift'),
            ),
          ),
        ),
        const SizedBox(height: 16),
        Card(
          elevation: 0,
          child: SwitchListTile(
            secondary: const Icon(Icons.translate, color: teal),
            title: const Text('বাংলা interface'),
            subtitle: const Text('Switch core counter labels to Bangla'),
            value: s.bangla,
            onChanged: (v) {
              s.bangla = v;
              s.changed();
            },
          ),
        ),
        const SizedBox(height: 16),
        Card(
          elevation: 0,
          child: ListTile(
            leading: const Icon(Icons.open_in_new, color: teal),
            title: const Text('ERPNext workspace'),
            subtitle: const Text(
              'Purchases, reports, returns and administration',
            ),
            onTap: s.demo
                ? () => toast(context, 'Connect your pharmacy to open ERPNext.')
                : () => launchUrl(
                    Uri.parse('${s.api!.site}/app'),
                    mode: LaunchMode.externalApplication,
                  ),
          ),
        ),
        const SizedBox(height: 32),
        OutlinedButton.icon(
          onPressed: () async {
            final confirmed = await showDialog<bool>(
              context: context,
              builder: (ctx) => AlertDialog(
                title: const Text('Sign out of counter?'),
                content: Text(
                  s.outbox.isEmpty
                      ? 'Your drafts stay on this device for this account.'
                      : '${s.outbox.length} pending requests remain on this device. Sign in with this same account and counter to sync them.',
                ),
                actions: [
                  TextButton(
                    onPressed: () => Navigator.pop(ctx, false),
                    child: const Text('Stay'),
                  ),
                  FilledButton(
                    onPressed: () => Navigator.pop(ctx, true),
                    child: const Text('Sign out'),
                  ),
                ],
              ),
            );
            if (confirmed == true) await s.logout();
          },
          icon: const Icon(Icons.logout),
          label: const Text('Sign out'),
        ),
      ],
    );
  }
}
