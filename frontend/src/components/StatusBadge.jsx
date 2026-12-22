import React from 'react';
import { getStatusBadgeClasses } from '../utils/format';

export function StatusBadge({ status, className = '' }) {
  if (!status) return null;
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border tracking-wide ${getStatusBadgeClasses(
        status
      )} ${className}`}
    >
      {status.replace(/_/g, ' ')}
    </span>
  );
}
