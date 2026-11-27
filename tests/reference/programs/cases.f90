program reference_cases
  use iso_fortran_env, only: int8, int32, int64, real32, real64
  implicit none
  integer :: u, ios, a, b, c, d, e, record, initial_unit
  integer(int32) :: words(3), last_word
  real(real32) :: x4
  real(real64) :: x8
  logical(kind=1) :: enabled
  character(len=64) :: mode
  character(len=6) :: text, raw
  character(len=8) :: internal_result
  character(len=6) :: internal_records(2)
  character(len=256) :: all_codes, all_result
  character(len=254) :: external_codes
  character(len=40) :: decimal_mode, blank_mode, pad_mode, round_mode, encoding_mode
  call get_command_argument(1, mode)

  select case(trim(mode))
  case('mixed')
    call open_input()
    read(u,*,iostat=ios) a, x4, x8, enabled, text
    call condition('condition', ios)
    if (ios == 0) then
      print '(a,1x,i0)', 'integer', a
      print '(a,1x,z8.8)', 'real32_bits', transfer(x4,0_int32)
      print '(a,1x,z16.16)', 'real64_bits', transfer(x8,0_int64)
      print '(a,1x,i0)', 'logical', merge(1,0,enabled)
      call hex_text('character_hex',text)
    end if
  case('sequence')
    call open_input()
    read(u,*,iostat=ios) a,b,c
    call condition('first_condition',ios)
    if (ios == 0) print '(a,3(1x,i0))', 'first',a,b,c
    read(u,*,iostat=ios) d,e
    call condition('second_condition',ios)
    if (ios == 0) print '(a,2(1x,i0))', 'second',d,e
    read(u,*,iostat=ios) a
    call condition('last_condition',ios)
  case('eof','error')
    call open_input()
    open(newunit=initial_unit,file='initial.dat',status='old',action='read')
    read(initial_unit,*,iostat=ios) a,b
    if (ios /= 0) error stop 'Invalid initial-state fixture'
    close(initial_unit)
    read(u,*,iostat=ios) a,b
    call condition('condition',ios)
    if (ios == 0) print '(a,2(1x,i0))', 'values',a,b
    ! On error/EOF no read destination is evaluated, even if memory changed.
  case('null_slash')
    call open_input()
    open(newunit=initial_unit,file='initial.dat',status='old',action='read')
    read(initial_unit,*,iostat=ios) a,b,c
    if (ios /= 0) error stop 'Invalid initial-state fixture'
    close(initial_unit)
    read(u,*,iostat=ios) a,b,c
    call condition('condition',ios)
    if (ios == 0) print '(a,3(1x,i0))', 'values',a,b,c
  case('empty')
    call open_input()
    read(u,*,iostat=ios)
    call condition('empty_condition',ios)
    read(u,*,iostat=ios) a
    call condition('next_condition',ios)
    if (ios == 0) print '(a,1x,i0)', 'next',a
  case('lines')
    call open_input()
    record=0
    do
      read(u,'(a)',iostat=ios) text
      if (ios /= 0) exit
      record=record+1
      write(mode,'(a,i0)') 'record_',record
      call hex_text(trim(mode),text)
    end do
    print '(a,1x,i0)', 'records',record
    call condition('last_condition',ios)
  case('internal_bytes')
    open(newunit=u,file='input.dat',status='old',access='stream',form='unformatted',action='read')
    read(u,iostat=ios) raw
    if (ios /= 0) error stop 'Fixture requires exactly six readable bytes'
    close(u)
    read(raw,'(a)',iostat=ios) internal_result
    call condition('condition',ios)
    if (ios == 0) call hex_text('character_hex',internal_result)
  case('internal_restart')
    open(newunit=u,file='input.dat',status='old',access='stream',form='unformatted',action='read')
    read(u,iostat=ios) raw
    if (ios /= 0) error stop 'Fixture requires six bytes'
    close(u)
    read(raw,*,iostat=ios) a
    call condition('first_condition',ios)
    if (ios == 0) print '(a,1x,i0)', 'first',a
    read(raw,*,iostat=ios) b
    call condition('second_condition',ios)
    if (ios == 0) print '(a,1x,i0)', 'second',b
  case('internal_array')
    open(newunit=u,file='input.dat',status='old',access='stream',form='unformatted',action='read')
    read(u,iostat=ios) internal_records
    if (ios /= 0) error stop 'Fixture requires twelve bytes'
    close(u)
    read(internal_records,*,iostat=ios) a,b,c
    call condition('first_condition',ios)
    if (ios == 0) print '(a,3(1x,i0))', 'first',a,b,c
    read(internal_records,*,iostat=ios) d
    call condition('second_condition',ios)
    if (ios == 0) print '(a,1x,i0)', 'second',d
  case('all_codes')
    open(newunit=u,file='input.dat',status='old',access='stream',form='unformatted',action='read')
    read(u,iostat=ios) all_codes
    if (ios /= 0) error stop 'Fixture requires 256 bytes'
    close(u)
    read(all_codes,'(a)',iostat=ios) all_result
    call condition('condition',ios)
    if (ios == 0) call hex_text('character_hex',all_result)
  case('external_codes')
    call open_input()
    read(u,'(a)',iostat=ios) external_codes
    call condition('condition',ios)
    if (ios == 0) call hex_text('character_hex',external_codes)
  case('fields')
    call open_input()
    read(u,'(a13)',iostat=ios) text
    call condition('wide_condition',ios)
    if (ios == 0) call hex_text('wide_hex',text)
    read(u,'(a3)',iostat=ios) text
    call condition('short_condition',ios)
    if (ios == 0) call hex_text('short_hex',text)
  case('modes')
    call open_input()
    inquire(unit=u,decimal=decimal_mode,blank=blank_mode,pad=pad_mode,round=round_mode,encoding=encoding_mode)
    print '(a,1x,a)', 'decimal',trim(decimal_mode)
    print '(a,1x,a)', 'blank',trim(blank_mode)
    print '(a,1x,a)', 'pad',trim(pad_mode)
    print '(a,1x,a)', 'round',trim(round_mode)
    print '(a,1x,a)', 'encoding',trim(encoding_mode)
  case('binary')
    open(newunit=initial_unit,file='initial.dat',status='old',action='read')
    read(initial_unit,*,iostat=ios) words,last_word
    if (ios /= 0) error stop 'Invalid initial-state fixture'
    close(initial_unit)
    open(newunit=u,file='records.bin',status='replace',form='unformatted',access='sequential')
    write(u) words
    write(u) last_word
    rewind(u)
    read(u,iostat=ios) words(1)
    call condition('first_condition',ios)
    if (ios == 0) print '(a,1x,i0)', 'first',words(1)
    read(u,iostat=ios) last_word
    call condition('second_condition',ios)
    if (ios == 0) print '(a,1x,i0)', 'second',last_word
    backspace(u)
    backspace(u)
    read(u,iostat=ios) words
    call condition('backspace_condition',ios)
    if (ios == 0) print '(a,3(1x,i0))', 'backspace_values',words
    close(u)
  case default
    error stop 'Unknown case'
  end select
contains
  subroutine open_input()
    open(newunit=u,file='input.dat',status='old',action='read',form='formatted',access='sequential')
  end subroutine
  subroutine condition(key,status)
    character(len=*),intent(in) :: key
    integer,intent(in) :: status
    if (status == 0) then
      print '(a,1x,a)', key,'OK'
    else if (is_iostat_end(status)) then
      print '(a,1x,a)', key,'EOF'
    else if (is_iostat_eor(status)) then
      print '(a,1x,a)', key,'EOR'
    else
      print '(a,1x,a)', key,'ERROR'
    end if
    print '(a,1x,i0)', key//'_iostat',status
  end subroutine
  subroutine hex_text(key,value)
    character(len=*),intent(in) :: key,value
    integer :: i
    write(*,'(a,1x)',advance='no') key
    do i=1,len(value)
      write(*,'(z2.2)',advance='no') iachar(value(i:i))
    end do
    write(*,*)
  end subroutine
end program
