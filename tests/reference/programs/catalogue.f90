program catalogue
  use iso_fortran_env
  implicit none
  print '(a,*(1x,i0))', 'integer_kinds', integer_kinds
  print '(a,*(1x,i0))', 'real_kinds', real_kinds
  print '(a,*(1x,i0))', 'logical_kinds', logical_kinds
  print '(a,*(1x,i0))', 'character_kinds', character_kinds
  print '(a,1x,i0)', 'default_integer', kind(0)
  print '(a,1x,i0)', 'default_real', kind(0.0)
  print '(a,1x,i0)', 'double_precision', kind(0.0d0)
  print '(a,1x,i0)', 'default_logical', kind(.true.)
  print '(a,1x,i0)', 'default_character', kind('a')
  print '(a,1x,i0)', 'file_storage_size', file_storage_size
  print '(a,1x,i0)', 'numeric_storage_size', numeric_storage_size
  print '(a,1x,i0)', 'character_storage_size', character_storage_size
end program
