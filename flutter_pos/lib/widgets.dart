import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import 'main.dart';
import 'store.dart';

String money(num value) => NumberFormat('#,##0.00').format(value);
void toast(BuildContext context, Object message) =>
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(cleanError(message)),
        behavior: SnackBarBehavior.floating,
      ),
    );

class Brand extends StatelessWidget {
  const Brand({super.key, this.compact = false});
  final bool compact;
  @override
  Widget build(BuildContext context) => FittedBox(
    fit: BoxFit.scaleDown,
    alignment: Alignment.centerLeft,
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 42,
          height: 42,
          decoration: BoxDecoration(
            color: teal,
            borderRadius: BorderRadius.circular(13),
          ),
          child: const Icon(Icons.add_rounded, color: Colors.white, size: 32),
        ),
        if (!compact) ...[
          const SizedBox(width: 10),
          const Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'prescriptoo',
                style: TextStyle(
                  fontSize: 21,
                  fontWeight: FontWeight.w800,
                  letterSpacing: -.7,
                ),
              ),
              Text(
                'PHARMACY POS',
                style: TextStyle(
                  fontSize: 9,
                  color: muted,
                  fontWeight: FontWeight.w700,
                  letterSpacing: 2,
                ),
              ),
            ],
          ),
        ],
      ],
    ),
  );
}

class Pill extends StatelessWidget {
  const Pill({super.key, required this.label, this.color = teal, this.icon});
  final String label;
  final Color color;
  final IconData? icon;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
    decoration: BoxDecoration(
      color: color.withValues(alpha: .08),
      borderRadius: BorderRadius.circular(7),
    ),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (icon != null) ...[
          Icon(icon, size: 10, color: color),
          const SizedBox(width: 5),
        ],
        Text(
          label,
          style: TextStyle(
            fontSize: 10,
            fontWeight: FontWeight.w700,
            color: color,
          ),
        ),
      ],
    ),
  );
}

Widget emptyState(
  IconData icon,
  String title,
  String subtitle, {
  VoidCallback? action,
}) => Center(
  child: Padding(
    padding: const EdgeInsets.all(26),
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          padding: const EdgeInsets.all(20),
          decoration: const BoxDecoration(
            color: Color(0xFFF0F5F3),
            shape: BoxShape.circle,
          ),
          child: Icon(icon, size: 36, color: teal.withValues(alpha: .6)),
        ),
        const SizedBox(height: 20),
        Text(
          title,
          textAlign: TextAlign.center,
          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 17),
        ),
        const SizedBox(height: 8),
        Text(
          subtitle,
          textAlign: TextAlign.center,
          style: const TextStyle(color: muted, height: 1.5, fontSize: 13),
        ),
        if (action != null)
          TextButton(onPressed: action, child: const Text('Try again')),
      ],
    ),
  ),
);
