import React from 'react';

declare global {
  namespace JSX {
    interface IntrinsicElements {
      'lord-icon': React.DetailedHTMLProps<React.HTMLAttributes<HTMLElement>, HTMLElement> & {
        src?: string;
        trigger?: string;
        delay?: string | number;
        colors?: string;
        state?: string;
        active?: string;
        style?: React.CSSProperties;
      };
    }
  }
}
