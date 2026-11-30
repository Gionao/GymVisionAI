import { registerLocaleData } from '@angular/common';
import locale from '@angular/common/locales/it';
import { LOCALE_ID } from '@angular/core';

export function provideLocaleData() {
  registerLocaleData(locale);
  return [{ provide: LOCALE_ID, useValue: 'it-IT' }];
}
